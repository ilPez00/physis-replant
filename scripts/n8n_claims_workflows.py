#!/usr/bin/env python3
"""Emit the three n8n workflows `scripts/n8n_claims_test.py` requires.

That test drives /webhook/replant-claims (run, record on miss),
/webhook/replant-claims-run (run only) and /webhook/replant-claims-record
(record only). They used to be built by hand in the n8n editor and were never
committed, so "run the claims test" started with clicking. This writes them, so
the only inputs are a bridge URL and a token:

    python3 scripts/n8n_claims_workflows.py \
      --bridge http://127.0.0.1:8799 --token "$TOKEN" --out .n8n-flows

Then, with a running n8n (docker exec -i -u node <ctr> for the container CLI):

    n8n import:workflow --separate --input .n8n-flows
    for id in $(n8n list:workflow --onlyId | cut -d'|' -f1); do
      n8n publish:workflow --id="$id"; n8n update:workflow --id="$id" --active=true
    done

n8n 3.x registers a production webhook only after publish; an `active` row
alone is not enough, and a webhook node imported without a `webhookId` never
registers at all. Both are handled here.

No model, no network: pure JSON generation.
"""
import argparse
import json
import pathlib
import uuid

PATHS = {
    "loop": ("replant-claims", True),
    "run": ("replant-claims-run", False),
    "record": ("replant-claims-record", False),
}


def http_node(name, url, token, body, accept_errors=False):
    """body is either a literal dict or a raw n8n expression string (contains '={{')."""
    encoded = body if isinstance(body, str) else json.dumps(body)
    options = {"timeout": 120000}
    if accept_errors:
        # A failed/blocked recipe is 422/409 by design. The claims test asserts
        # on that receipt, so the node must return the body instead of throwing.
        options["response"] = {"response": {"neverError": True}}
    return {"id": str(uuid.uuid4()), "name": name, "type": "n8n-nodes-base.httpRequest",
            "typeVersion": 4.2, "position": [260, 0], "retryOnFail": False,
            "parameters": {"method": "POST", "url": url, "sendHeaders": True,
                           "headerParameters": {"parameters": [
                               {"name": "Authorization", "value": "Bearer " + token}]},
                           "sendBody": True, "specifyBody": "json",
                           "jsonBody": encoded, "options": options}}


def workflow(kind, bridge, token):
    # The claims test POSTs the body it wants executed, so these flows forward it
    # instead of hardcoding a request: /webhook/replant-claims gets
    # {request, record}, -run gets the request, -record gets {request,recipe,trace}.
    path, _loop = PATHS[kind]
    webhook = {"id": str(uuid.uuid4()), "name": "Webhook", "type": "n8n-nodes-base.webhook",
               "typeVersion": 2, "position": [0, 0], "webhookId": uuid.uuid4().hex,
               "parameters": {"httpMethod": "POST", "path": path,
                              "responseMode": "lastNode", "options": {}}}
    nodes = [webhook]
    connections = {}
    if kind != "record":
        forward = "={{ JSON.stringify($json.body.request) }}" if kind == "loop" else "={{ JSON.stringify($json.body) }}"
        nodes.append(http_node("Replant Run", bridge + "/run", token, forward,
                               accept_errors=True))
        connections["Webhook"] = {"main": [[{"node": "Replant Run", "type": "main", "index": 0}]]}
        connections["Replant Run"] = {"main": []}
    if kind == "run":
        connections["Replant Run"]["main"] = [[{"node": "Done", "type": "main", "index": 0}]]
        nodes.append({"id": str(uuid.uuid4()), "name": "Done", "type": "n8n-nodes-base.noOp",
                      "typeVersion": 1, "position": [520, 0], "parameters": {}})
    else:
        # At the record node the incoming item is the /run receipt, so the
        # request body must be read back from the webhook item, not $json.
        record_body = ("={{ JSON.stringify($('Webhook').first().json.body.record) }}"
                       if kind == "loop" else "={{ JSON.stringify($json.body) }}")
        if kind == "record":
            connections["Webhook"] = {"main": [[{"node": "Replant Record", "type": "main", "index": 0}]]}
        nodes.append(http_node("Replant Record", bridge + "/record", token, record_body,
                               accept_errors=True))
        done = {"id": str(uuid.uuid4()), "name": "Done", "type": "n8n-nodes-base.noOp",
                "typeVersion": 1, "position": [780, 0], "parameters": {}}
        nodes.append(done)
        if kind == "loop":
            def equals(status):
                return {"conditions": {
                    "options": {"caseSensitive": True, "leftValue": "",
                                "typeValidation": "strict", "version": 2},
                    "conditions": [{"id": str(uuid.uuid4()), "leftValue": "={{ $json.status }}",
                                    "rightValue": status,
                                    "operator": {"type": "string", "operation": "equals"}}],
                    "combinator": "and"},
                    "renameOutput": True, "outputKey": status}
            nodes.append({"id": str(uuid.uuid4()), "name": "Route Status",
                          "type": "n8n-nodes-base.switch", "typeVersion": 3, "position": [520, 0],
                          "parameters": {"rules": {"values": [equals("succeeded"), equals("miss")]}}})
            connections["Replant Run"]["main"] = [[{"node": "Route Status", "type": "main", "index": 0}]]
            connections["Route Status"] = {"main": [
                [{"node": "Done", "type": "main", "index": 0}],
                [{"node": "Replant Record", "type": "main", "index": 0}]]}
            connections["Replant Record"] = {"main": [[{"node": "Done", "type": "main", "index": 0}]]}
        else:
            connections["Replant Record"] = {"main": [[{"node": "Done", "type": "main", "index": 0}]]}
    # Deterministic id: a retried import updates the same workflow rather than
    # adding a duplicate. Duplicates matter because two workflows owning one
    # webhook path block publishing, and the import can be retried when the CLI
    # races the running server on the shared sqlite file.
    identifier = uuid.uuid5(uuid.NAMESPACE_URL, "replant-claims-" + kind).hex
    return {"id": identifier, "name": "replant-claims-" + kind,
            "nodes": nodes, "connections": connections,
            "active": False, "settings": {"executionOrder": "v1"}}


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--bridge", required=True, help="replant serve base URL reachable from n8n")
    parser.add_argument("--token", required=True, help="the bridge bearer token (never commit it)")
    parser.add_argument("--out", required=True, type=pathlib.Path,
                        help="output directory; must not already exist")
    args = parser.parse_args()
    if not args.bridge.startswith("http://"):
        parser.error("--bridge must be an http:// URL; the bridge serves no TLS")
    args.out.mkdir(parents=True, exist_ok=False)
    for kind in PATHS:
        path = args.out / f"{kind}.json"
        path.write_text(json.dumps(workflow(kind, args.bridge.rstrip("/"), args.token), indent=2))
        print(f"wrote {path} (webhook /webhook/{PATHS[kind][0]})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
