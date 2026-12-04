// Copies the compiled ABI to blockchain/abi/ so the Python backend can load it without Hardhat.
const fs = require("fs");
const path = require("path");

const artifact = require(path.join(__dirname, "..", "artifacts", "contracts", "EnergyTradeRegistry.sol",
  "EnergyTradeRegistry.json"));
const outDir = path.join(__dirname, "..", "abi");
fs.mkdirSync(outDir, { recursive: true });
fs.writeFileSync(path.join(outDir, "EnergyTradeRegistry.json"),
  JSON.stringify({ contractName: artifact.contractName, abi: artifact.abi }, null, 2));
console.log("ABI exported to", path.join(outDir, "EnergyTradeRegistry.json"));
