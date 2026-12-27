import math
from datetime import datetime, timedelta

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models
from app.exceptions import BadRequestError, NotFoundError
from app.schemas.sensor import SensorRegister
from app.services import measurement_service


def get_sensors(
    db: Session,
):
    return db.query(models.Sensor).all()


def get_sensor_by_id(
    db: Session,
    sensor_id: int,
) -> models.Sensor | None:
    return db.get(models.Sensor, sensor_id)


def get_sensor_by_device_and_uid(
    db: Session,
    device_id: int,
    sensor_uid: str,
) -> models.Sensor | None:
    return (
        db.query(models.Sensor)
        .filter(
            models.Sensor.device_id == device_id, models.Sensor.sensor_uid == sensor_uid
        )
        .first()
    )


def get_sensor_or_raise(
    db: Session,
    sensor_id: int,
) -> models.Sensor:
    sensor = get_sensor_by_id(db, sensor_id)

    if sensor is None:
        raise NotFoundError("Sensor not found")

    return sensor


def get_sensor_measurement_buckets(
    db: Session,
    sensor_id: int,
    start: datetime,
    end: datetime | None = None,
    max_points: int = 300,
):
    sensor = get_sensor_or_raise(db, sensor_id)

    if end is None:
        end = models.utcnow()
    if start >= end:
        raise BadRequestError("Start time must be before end time")

    # Round up so the range never needs more than max_points buckets
    total_seconds = (end - start).total_seconds()
    bucket_seconds = max(1, math.ceil(total_seconds / max_points))

    # date_bin rounds every timestamp down to the start of its bucket,
    # counted from start. The same expression is used to select, group and sort.
    bucket_start = func.date_bin(
        timedelta(seconds=bucket_seconds),
        models.Measurement.created_at,
        start,
    )

    return (
        db.query(
            models.Measurement.metric,
            models.Measurement.unit,
            bucket_start.label("bucket_start"),
            func.avg(models.Measurement.value).label("value"),
            func.count().label("count"),
        )
        .filter(
            models.Measurement.sensor_id == sensor.id,
            models.Measurement.created_at >= start,
            models.Measurement.created_at <= end,
        )
        .group_by(
            models.Measurement.metric,
            models.Measurement.unit,
            bucket_start,
        )
        .order_by(
            models.Measurement.metric,
            bucket_start,
        )
        .all()
    )


def get_sensor_measurements(
    db: Session,
    sensor_id: int,
    limit: int = 100,
    start: datetime | None = None,
    end: datetime | None = None,
):
    query = db.query(models.Measurement).filter(
        models.Measurement.sensor_id == sensor_id
    )

    if start is not None:
        query = query.filter(models.Measurement.created_at >= start)

    if end is not None:
        query = query.filter(models.Measurement.created_at <= end)

    return query.order_by(models.Measurement.created_at.desc()).limit(limit).all()


def get_latest_measurements(
    db: Session,
    sensor_id: int,
):
    return measurement_service.get_latest_measurements_for_sensors(
        db,
        [sensor_id],
    )


def register_sensor(
    db: Session,
    data: SensorRegister,
):
    # Find device
    device = (
        db.query(models.Device)
        .filter(models.Device.device_uid == data.device_uid)
        .first()
    )

    if device is None:
        raise NotFoundError("Device not found")

    # Find sensor

    sensor = get_sensor_by_device_and_uid(db, device.id, data.sensor_uid)

    # Sensor doesn't exist -> create it
    if sensor is None:
        sensor = models.Sensor(
            sensor_uid=data.sensor_uid,
            name=data.name,
            sensor_type=data.sensor_type,
            device_id=device.id,
        )

        db.add(sensor)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            existing = get_sensor_by_device_and_uid(db, device.id, data.sensor_uid)
            if existing is None:
                raise
            return existing, False
        db.refresh(sensor)
        return sensor, True

    # Sensor already exists on this device
    return sensor, False
