# ShopPilot AI contributor instructions

Read [the API contract](contracts/api.md) and [the JSON examples](contracts/examples.json) before implementing features. Agree on shared contract changes with all three members before editing the contract.

| Branch | Owns |
| --- | --- |
| `feat/frontend` | `frontend/**`, `docs/demo.md`, submission materials, and integration |
| `feat/backend` | `backend/**` except the agents and agent tests, `database/**`, and backend deployment configuration |
| `feat/agents` | `backend/app/agents/**` and `backend/tests/test_agents*` |

Coordinate changes outside your area with the file owner. Open small pull requests into `main`, merge in `origin/main` before review, and run the checks relevant to your change. The repository owner coordinates merges and contract updates. Avoid direct feature pushes to `main` and force-pushes to shared branches.

Use integer paise, whole-unit quantities, and fictional data. Store credentials in local files or hosted environment variables. Document configuration with placeholder values in `.env.example`. Scope demo data to the active session or an equivalent isolated demo. Approval updates the plan status only. The core demo runs without an LLM key.
