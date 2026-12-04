# Blockchain guide

## What goes on-chain
`EnergyTradeRegistry` (`blockchain/contracts/EnergyTradeRegistry.sol`) stores, per trade:
`keccak256(trade reference)` as ID, `keccak256(community code)` for seller and buyer, energy (Wh),
price (micro-units per kWh), the SHA-256 **terms hash**, status, latest **evidence hash**, settlement flag
and whether settlement was simulated. No names, emails, meter readings or addresses of people.
Events: `TradeRegistered`, `TradeStatusUpdated`, `SettlementRecorded`, `RegistrarUpdated`.
The on-chain state machine mirrors the backend; invalid transitions revert.

## Modes (`BLOCKCHAIN_MODE`)
| Mode | Behaviour |
|---|---|
| `simulated` (default) | A `blockchain_transactions` row with status `simulated`; **no** tx hash, block or address (enforced by a DB check constraint). UI: "Simulated ledger". |
| `local` | Real transactions to a Hardhat node. Verified: full lifecycle confirmed, revert → `failed` with the real error, automine off → `pending` until refreshed. |
| `sepolia` | Same code; explorer links to sepolia.etherscan.io. Not tested in development (needs RPC + funded key). |

If the chain is unreachable, misconfigured or a transaction reverts, the record is stored as `failed`
with the error text and the business workflow continues. Pending transactions can be re-checked from the
Ledger page (`POST /api/blockchain/transactions/{id}/refresh`). `GET /api/blockchain/events` reads contract
logs and flags whether each matches a database record.

## Local chain
```bash
cd blockchain
npm install
npm run compile            # writes abi/EnergyTradeRegistry.json for the backend
npx hardhat node           # keep running; prints 20 funded TEST accounts and their keys
npm run deploy:local       # prints the contract address; saved to deployments/localhost.json
```
Then in `.env`:
```
BLOCKCHAIN_MODE=local
BLOCKCHAIN_RPC_URL=http://127.0.0.1:8545
BLOCKCHAIN_PRIVATE_KEY=<Account #0 key printed by `npx hardhat node` – public test key, never use elsewhere>
BLOCKCHAIN_CONTRACT_ADDRESS=<address from deploy>
```
Restart the API. A fresh Hardhat node forgets everything when stopped — redeploy and re-seed after
restarting it.

## Sepolia
1. Get an RPC URL from a provider and a test account funded with Sepolia ETH from a faucet.
2. `.env`: `BLOCKCHAIN_MODE=sepolia`, `BLOCKCHAIN_RPC_URL=…`, `BLOCKCHAIN_PRIVATE_KEY=…` (test key only).
3. `cd blockchain && npm run deploy:sepolia`, put the address in `BLOCKCHAIN_CONTRACT_ADDRESS`.
4. Restart the API, open Integrations → "Energy trade registry" → Test connection.
Expect 10–60 s confirmations; records stay `pending` until mined (use "Check" on the Ledger page).
`BLOCKCHAIN_RECEIPT_TIMEOUT_SECONDS` controls how long the API waits synchronously.

## Compiler download blocked?
Set `HARDHAT_USE_LOCAL_SOLCJS=1` to compile with the `solc` npm package instead of downloading the native
compiler from binaries.soliditylang.org.
