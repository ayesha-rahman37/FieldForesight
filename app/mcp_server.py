import os
import sys
import logging
import warnings
import json
from typing import Any, Dict, List
from dotenv import load_dotenv

load_dotenv()

# Suppress unwanted stdout/stderr warnings from underlying libraries in stdio mode
warnings.filterwarnings("ignore")

from mcp.server.fastmcp import FastMCP
from app.database import SessionLocal
from app.services.prediction_service import NoSeasonalModelError, get_prediction
from app.services.ndvi_service import get_ndvi_for_region
from app.services.rag_service import retrieve
from app.services.llm_service import generate_llm_text
from app.services.guardrails import (
    validate_tool_arguments,
    sanitize_tool_error,
    wrap_tool_result,
    screen_retrieved_text,
    check_output_guardrail,
    ValidationError,
)

# Configure logger to output only to stderr
logger = logging.getLogger("FieldForesightMCP")
logger.setLevel(logging.INFO)
if not logger.handlers:
    stderr_handler = logging.StreamHandler(sys.stderr)
    stderr_handler.setFormatter(logging.Formatter("[%(asctime)s] [%(levelname)s] %(message)s"))
    logger.addHandler(stderr_handler)

mcp = FastMCP("FieldForesight", log_level="INFO")


def _validate_and_sanitize(tool_name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    """Validate MCP tool arguments and return sanitized dict or error dict."""
    try:
        return validate_tool_arguments(tool_name, args)
    except ValidationError as ve:
        logger.warning(f"MCP {tool_name} argument validation failed: {ve}")
        return {"_validation_error": f"Invalid argument: {ve.field or 'unknown'}"}


@mcp.tool()
def predict_crop_yield(
    crop: str,
    region: str,
    season: str,
    variety: str = "HYV",
    cropping_type: str = "single",
) -> Dict[str, Any]:
    """Predict seasonal crop yield (metric tons per hectare). No annual fallback.

    Args:
        crop: Target crop name (e.g. 'Rice', 'Wheat', 'Potato', 'Maize', 'Mustard', 'Lentil').
        region: Bangladesh district/region name (e.g. 'Rangpur', 'Dinajpur', 'Dhaka').
        season: Season (Aus, Aman, Boro, Rabi, Kharif).
        variety: Seed variety code or type (e.g. 'HYV', 'Local', 'Hybrid').
        cropping_type: Cropping pattern ('single', 'intercrop', 'mixed').
    """
    # Validate arguments
    validated = _validate_and_sanitize("tool_predict_crop_yield", {
        "crop": crop, "region": region, "season": season, "variety": variety
    })
    if "_validation_error" in validated:
        return validated

    db = SessionLocal()
    try:
        prediction = get_prediction(
            crop=validated["crop"],
            region=validated["region"],
            season=validated["season"],
            variety=validated["variety"],
            cropping_type=cropping_type,
            db=db,
        )
        return wrap_tool_result("tool_predict_crop_yield", prediction, {"args": validated})
    except NoSeasonalModelError as exc:
        return {"status": "no_seasonal_model", "message": str(exc), "args": validated}
    except Exception as exc:
        return sanitize_tool_error(exc, "tool_predict_crop_yield")
    finally:
        db.close()


@mcp.tool()
def get_district_ndvi(region: str) -> Dict[str, Any]:
    """Retrieve the latest satellite NDVI (vegetation index) and canopy health status for a district.

    Args:
        region: Bangladesh district name (e.g. 'Rangpur', 'Dinajpur', 'Dhaka').
    """
    validated = _validate_and_sanitize("tool_get_satellite_vegetation_health", {"region": region})
    if "_validation_error" in validated:
        return validated

    db = SessionLocal()
    try:
        ndvi_res = get_ndvi_for_region(validated["region"], db)
        if hasattr(ndvi_res, "model_dump"):
            result = ndvi_res.model_dump(mode="json")
        else:
            result = ndvi_res.dict()
        return wrap_tool_result("tool_get_satellite_vegetation_health", result, {"args": validated})
    except Exception as exc:
        return sanitize_tool_error(exc, "tool_get_satellite_vegetation_health")
    finally:
        db.close()


@mcp.tool()
def get_bangla_advisory(
    crop: str,
    region: str,
    risk_context: str,
) -> Dict[str, Any]:
    """Generate grounded agricultural advisory in Bangla for farmers using RAG guidelines and Groq LLM.

    Args:
        crop: Target crop name (e.g. 'Rice', 'Wheat').
        region: Bangladesh district or region (e.g. 'Rangpur').
        risk_context: Observed risk condition or topic (e.g. 'ব্লাস্ট রোগ', 'খরা পরিস্থিতি', 'কীটপতঙ্গ আক্রমণ').
    """
    # Validate crop and region
    crop_validated = _validate_and_sanitize(
        "tool_get_bangla_advisory",
        {"crop": crop, "region": region, "risk_context": risk_context},
    )
    if "_validation_error" in crop_validated:
        return crop_validated

    # Validate risk_context length
    if not risk_context or len(risk_context.strip()) > 200:
        return {"error": "Risk context must be 1-200 characters"}

    # Screen risk_context: it is interpolated into the LLM prompt below.
    risk_context, _ctx_flagged = screen_retrieved_text(risk_context.strip(), "mcp_risk_context")

    db = SessionLocal()
    try:
        # 1. RAG retrieval
        guidelines_text = ""
        source_labels: List[str] = []
        try:
            chunks = retrieve(query=f"{crop} {risk_context}", crop=crop, k=3)
            if chunks:
                guideline_parts = []
                for c in chunks:
                    title = c.get("title", "")
                    sec = c.get("section", "")
                    label = f"{title} ({sec})" if sec else title
                    if label and label not in source_labels:
                        source_labels.append(label)
                    chunk_text, _chunk_flagged = screen_retrieved_text(
                        str(c.get("text", "")), "mcp_rag_chunk"
                    )
                    guideline_parts.append(f"[{label}]:\n{chunk_text}")
                guidelines_text = "\n\n".join(guideline_parts)
        except Exception as rag_err:
            logger.warning(f"RAG retrieval unavailable: {rag_err}")
            return {"error": "RAG knowledge base service is not available"}

        if not guidelines_text:
            guidelines_text = "কোনো সরাসরি সরকারি নির্দেশিকা চাঙ্ক পাওয়া যায়নি।"

        # 2. Check Groq API configuration
        api_key = os.getenv("GROQ_API_KEY", "").strip()
        if not api_key:
            return {"error": "Groq LLM service is not available"}

        # 3. Call Groq service
        prompt = (
            f"তুমি বাংলাদেশ কৃষি গবেষণা কাউন্সিল (BARC) ও ডিএই (DAE)-এর একজন কৃষি বিশেষজ্ঞ।\n"
            f"ফসল: {crop}\n"
            f"অঞ্চল: {region}\n"
            f"ঝুঁকি/পরিস্থিতি: {risk_context}\n\n"
            f"সরকারি কৃষি গবেষণা নির্দেশিকা (Verified Knowledge Base):\n{guidelines_text}\n\n"
            f"উপরের নির্দেশিকার ভিত্তিতে কৃষকের জন্য খাঁটি বাংলায় ৩-৪ বাক্যে বাস্তবসম্মত ও সুস্পষ্ট করণীয় পরামर्श দাও।"
        )

        marker = "__GROQ_UNAVAILABLE__"
        advisory_text = generate_llm_text(prompt=prompt, fallback_text=marker)

        if advisory_text == marker or not advisory_text:
            return {"error": "Groq LLM service is not available or failed to respond"}

        # Output guardrail: ungrounded dosages replaced + disclaimer enforced.
        advisory_text, _og_warnings = check_output_guardrail(
            advisory_text, [{"tool": "tool_search_agronomic_documents", "result": guidelines_text}]
        )

        result = {
            "crop": crop,
            "region": region,
            "risk_context": risk_context,
            "advisory_bangla": advisory_text,
            "sources": source_labels,
        }
        return wrap_tool_result("get_bangla_advisory", result, {"source_type": "rag+llm", "trust_level": "medium"})
    except Exception as exc:
        return sanitize_tool_error(exc, "get_bangla_advisory")
    finally:
        db.close()


if __name__ == "__main__":
    mcp.run(transport="stdio")