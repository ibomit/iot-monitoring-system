from datetime import datetime

from fastapi import APIRouter, HTTPException, Query

from app.dependencies import DbSession
from app.security.dependencies import CurrentUser
from app.schemas.measurement import MeasurementResponse, MeasurementBucketResponse
from app.schemas.sensor import SensorRegister, SensorRegisterResponse, SensorResponse
from app.services import sensor_service

router = APIRouter(
    prefix="/api/sensors",
    tags=["Sensors"]
)

@router.get(
    "/{sensor_uid}/measurements/latest",
    response_model=list[MeasurementResponse],
)
def get_latest_sensor_measurements(
    sensor_uid: str,
    db: DbSession,
    current_user: CurrentUser
):
    sensor = sensor_service.get_sensor_by_uid(
        db,
        sensor_uid,
    )

    if sensor is None:
        raise HTTPException(
            status_code=404,
            detail="Sensor not found",
        )

    return sensor_service.get_latest_measurements(
        db,
        sensor.id,
    )


@router.get(
    "/{sensor_uid}/measurements",
    response_model=list[MeasurementResponse],
)
def get_sensor_measurements(
    sensor_uid: str,
    db: DbSession,
    current_user: CurrentUser,
    limit: int = Query(
        default=100,
        ge=1,
        le=1000,
    ),
    start: datetime | None = None,
    end: datetime | None = None
):
    if (
        start is not None
        and end is not None
        and start > end
    ):
        raise HTTPException(
            status_code=400,
            detail="Start time must be before end time"
        )
    sensor = sensor_service.get_sensor_by_uid(
        db,
        sensor_uid,
    )

    if sensor is None:
        raise HTTPException(
            status_code=404,
            detail="Sensor not found",
        )

    return sensor_service.get_sensor_measurements(
        db,
        sensor.id,
        limit,
        start=start,
        end=end
    )

@router.get(
    "/{sensor_uid}/measurements/buckets",
    response_model=list[MeasurementBucketResponse]
)
def get_sensor_measurement_buckets(
    sensor_uid: str,
    db: DbSession,
    current_user: CurrentUser,
    start: datetime,
    end: datetime | None = None,
    max_points: int = Query(
        default=300,
        ge=10,
        le=1000,
    ),
):
    return sensor_service.get_sensor_measurement_buckets(
        db=db,
        sensor_uid=sensor_uid,
        start=start,
        end=end,
        max_points=max_points,
    )

# Public on purpose: used by the ESP32 and the simulator
@router.post(
    "/register",
    response_model=SensorRegisterResponse
)
def register_sensor(
    data: SensorRegister,
    db: DbSession
):

    sensor, created = sensor_service.register_sensor(
        db,
        data
    )

    return {
        "message": (
            "Sensor registered"
            if created
            else "Sensor already registered"
        ),
        "sensor_id": sensor.id
    }


@router.get(
    "",
    response_model=list[SensorResponse]
)
def get_sensors(
    db: DbSession,
    current_user: CurrentUser
    ):
    return sensor_service.get_sensors(db)

