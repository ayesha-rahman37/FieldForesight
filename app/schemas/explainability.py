from typing import Any, Dict, Optional
from pydantic import BaseModel
class ExplainabilityResponse(BaseModel):
    prediction_id: int
    crop: str
    region: str
    contributions: Optional[Dict[str, float]] = None   #{"rainfall": 45.0, "soil": 30.0, "temperature": 25.0}
    top_factor: str = ""
    summary_text_bn: str
    # Honesty-gate fields: present only when real (non-placeholder) inputs were used.
    source_doc: Optional[str] = None
    trigger_inputs: Optional[Dict[str, Any]] = None
    verified: bool = False