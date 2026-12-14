"""Read-only stdio MCP server for comparing published model coverage snapshots."""
import json, os, re
from pathlib import Path
from deltalake import DeltaTable
from mcp.server.mcpserver import MCPServer

server=MCPServer("FieldForesight Training Coverage QA")
dataset=Path(os.environ["FF_QA_COVERAGE_TABLE"]).resolve()

@server.tool()
def training_coverage(crop: str = "", version: int = 1) -> str:
    """Count trained and skipped groups in a fixed public snapshot. Blank crop means all."""
    crop=crop.strip().lower()
    if crop and not re.fullmatch(r"[a-z]{1,30}",crop):
        raise ValueError("Use a crop name, e.g. wheat")
    if version not in (0,1):
        raise ValueError("Only the verified snapshots 0 and 1 are available")
    snapshot=DeltaTable(str(dataset),version=version)
    filters=[("crop","=",crop)] if crop else None
    table=snapshot.to_pyarrow_table(filters=filters,engine="datafusion")
    if table.num_rows == 0:
        raise ValueError("No training groups for this crop")
    trained=sum(table.column("trained").to_pylist())
    info=dict(crop=crop or "all",version=version,trained=trained,
              skipped=table.num_rows-trained,total=table.num_rows)
    if "source_commit" in table.column_names:
        info["source_commit"]=table.column("source_commit")[0].as_py()
    return json.dumps(info)

if __name__=="__main__":
    server.run(transport="stdio")
