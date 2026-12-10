from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class NDVIResponse(BaseModel):
    region: str
    vegetation_status: str
    ndvi_value: Optional[float] = None
    computed_at:  Optional[datetime] = None
    # Honesty fields: cache rows are estimates unless freshly computed.
    fresh: bool = False
    source: str = "ndvi_cache"