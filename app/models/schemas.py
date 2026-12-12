from typing import Optional

from pydantic import BaseModel


class PredictionRequest(BaseModel):
    crop: str
    region: str
    season: str
    variety: str = "HYV"
    cropping_type: str = "single"


class PredictionResponse(BaseModel):
    prediction_id: int
    predicted_yield: float
    lower_bound: float
    upper_bound: float
    season: str
    message: str
    model_version: str
    dataset_version: Optional[str] = None
    training_records: Optional[int] = None
    cache_hit: bool