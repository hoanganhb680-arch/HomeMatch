"""Execute both production clients against a real local Valhalla actor, offline."""

import asyncio
import json
import os
import sys
from collections import Counter
from pathlib import Path

import httpx
import valhalla
from app.research_geo import COSTING, Point, RouteQuery, measure_route
from app.research_matrix import MatrixRequest, measure_many


async def main():
    points = [
        Point(lat=a, lon=b)
        for a, b in json.loads(Path(sys.argv[1]).read_text(encoding="utf8"))
    ]
    origins, target = points[:-1], points[-1]
    engine = valhalla.Actor(json.loads(Path(sys.argv[2]).read_text(encoding="utf8")))
    os.environ["F02_LOCAL_MATRIX_URL"] = "http://localhost"
    os.environ["F02_VALHALLA_URL"] = "http://localhost"
    calls = Counter()

    def local(request):
        action = request.url.path
        calls[action] += 1
        if action == "/route":
            result = engine.route(json.loads(request.url.params["json"]))
        elif action == "/sources_to_targets":
            result = engine.matrix(json.loads(request.content))
        else:
            raise ValueError(action)
        return httpx.Response(200, json=result)

    records = []
    async with httpx.AsyncClient(transport=httpx.MockTransport(local)) as client:
        for mode in COSTING:

            async def batch(pins, mode=mode):
                return await measure_many(
                    client, MatrixRequest(origins=pins, destination=target, mode=mode)
                )

            estimates = await batch(origins)
            permuted = await batch([*reversed(origins), origins[0]])
            assert permuted == [*reversed(estimates), estimates[0]]
            for idx, (start, estimate) in enumerate(
                zip(origins, estimates, strict=True)
            ):
                record = {"index": idx, "mode": mode, "matrix": estimate}
                for direction, a, b in [
                    ("inbound", start, target),
                    ("outbound", target, start),
                ]:
                    route = await measure_route(
                        client, RouteQuery(origin=a, destination=b, mode=mode)
                    )
                    record[direction] = route.model_dump(exclude={"path"})
                records.append(record)
    print(calls)
    Path(sys.argv[3]).write_text(json.dumps(records, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    asyncio.run(main())
