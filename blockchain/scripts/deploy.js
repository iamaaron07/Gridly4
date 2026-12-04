// Deploys EnergyTradeRegistry and writes the address to blockchain/deployments/<network>.json.
// Usage: npm run deploy:local   |   npm run deploy:sepolia
const fs = require("fs");
const path = require("path");
const hre = require("hardhat");

async function main() {
  const [deployer] = await hre.ethers.getSigners();
  const net = await hre.ethers.provider.getNetwork();
  console.log(`Deploying from ${deployer.address} to ${hre.network.name} (chainId ${net.chainId})`);
  const Registry = await hre.ethers.getContractFactory("EnergyTradeRegistry");
  const registry = await Registry.deploy();
  const receipt = await registry.deploymentTransaction().wait();
  const address = await registry.getAddress();
  const out = {
    network: hre.network.name,
    chainId: Number(net.chainId),
    address,
    deployer: deployer.address,
    txHash: receipt.hash,
    blockNumber: receipt.blockNumber,
    deployedAt: new Date().toISOString(),
  };
  const dir = path.join(__dirname, "..", "deployments");
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, `${hre.network.name}.json`), JSON.stringify(out, null, 2));
  console.log(JSON.stringify(out, null, 2));
  console.log(`\nSet BLOCKCHAIN_CONTRACT_ADDRESS=${address} in your .env`);
}

main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
