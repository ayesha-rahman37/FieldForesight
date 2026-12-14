"""Live stdio contract checks against the local coverage MCP QA tool."""
import asyncio, json, os, sys
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    expected=json.loads(Path("app/data/models/seasonal_training_report.json").read_text())
    script=Path(__file__).with_name("coverage_mcp.py").resolve()
    params=StdioServerParameters(command=sys.executable,args=[str(script)],env={
        **os.environ,"FF_QA_COVERAGE_TABLE":str(Path(sys.argv[1]).resolve())
    })
    async with stdio_client(params) as (rd,wr):
        async with ClientSession(rd,wr) as s:
            await s.initialize()
            assert [t.name for t in (await s.list_tools()).tools]==["training_coverage"]
            for args in ({"version":0},{"version":1},{"version":1,"crop":"wheat"}):
                out=await s.call_tool("training_coverage",args)
                assert not out.is_error, out
                obj=json.loads(out.content[0].text)
                crop=args.get("crop")
                wanted=[sum(not crop or x["crop"].lower()==crop for x in expected[k]) for k in ("trained","skipped")]
                assert [obj["trained"],obj["skipped"],obj["total"]]==[*wanted,sum(wanted)]
                assert bool(obj.get("source_commit"))==(args["version"]==1)
                print(json.dumps(obj))
            assert (await s.call_tool("training_coverage",{"version":99})).is_error
            print("PASS: fixed-scope MCP stdio contract, crop filter, versions, invalid-version rejection")
asyncio.run(main())
