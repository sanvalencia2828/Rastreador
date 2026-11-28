"""Lugares donde el usuario ya dejó tarjetas: crear y editar."""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, field_validator, model_validator
from typing_extensions import Annotated

from app.schemas.cliente import PR_LAT, PR_LON

Nota = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
TOLERANCIA_RELOJ = timedelta(minutes=5)  # el reloj del celular puede ir un poco adelantado


def _no_futura(v: Optional[datetime]) -> Optional[datetime]:
    if v is not None and v > datetime.now(timezone.utc) + TOLERANCIA_RELOJ:
        raise ValueError("fecha_hora no puede ser futura")
    return v


class LugarCreate(BaseModel):
    lat: float = Field(ge=PR_LAT[0], le=PR_LAT[1])
    lon: float = Field(ge=PR_LON[0], le=PR_LON[1])
    nota: Optional[Nota] = None
    tf: bool = False
    tt: bool = False
    fecha_hora: Optional[AwareDatetime] = None  # sin red: la hora en que se marcó, no la del envío
    client_uuid: Optional[uuid.UUID] = None  # mismo valor en el reintento => no se duplica

    _fecha = field_validator("fecha_hora")(_no_futura)


class LugarPatch(BaseModel):
    """Solo cambian los campos enviados; nota "" o null la borra."""

    nota: Optional[Nota] = None
    tf: Optional[bool] = None
    tt: Optional[bool] = None
    fecha_hora: Optional[AwareDatetime] = None

    _fecha = field_validator("fecha_hora")(_no_futura)

    @model_validator(mode="after")
    def something_to_change(self):
        if not self.model_fields_set:
            raise ValueError("nada que cambiar")
        for f in ("tf", "tt", "fecha_hora"):
            if f in self.model_fields_set and getattr(self, f) is None:
                raise ValueError(f"{f} no puede ser null")
        return self
