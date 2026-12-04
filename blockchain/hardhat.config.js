require("@nomicfoundation/hardhat-toolbox");
require("dotenv").config({ path: require("path").resolve(__dirname, "..", ".env") });

const { subtask } = require("hardhat/config");
const { TASK_COMPILE_SOLIDITY_GET_SOLC_BUILD } = require("hardhat/builtin-tasks/task-names");

const SOLC_VERSION = "0.8.24";

// Optional: compile with the solc npm package (WASM) instead of downloading a native
// compiler from binaries.soliditylang.org. Useful behind restrictive firewalls.
// Enable with HARDHAT_USE_LOCAL_SOLCJS=1.
if (process.env.HARDHAT_USE_LOCAL_SOLCJS === "1") {
  subtask(TASK_COMPILE_SOLIDITY_GET_SOLC_BUILD, async (args, hre, runSuper) => {
    if (args.solcVersion === SOLC_VERSION) {
      const compilerPath = require.resolve("solc/soljson.js");
      return { compilerPath, isSolcJs: true, version: args.solcVersion, longVersion: require("solc").version() };
    }
    return runSuper();
  });
}

const sepoliaUrl = process.env.BLOCKCHAIN_MODE === "sepolia" ? process.env.BLOCKCHAIN_RPC_URL : process.env.SEPOLIA_RPC_URL;
const pk = process.env.BLOCKCHAIN_PRIVATE_KEY;

/** @type import('hardhat/config').HardhatUserConfig */
module.exports = {
  solidity: { version: SOLC_VERSION, settings: { optimizer: { enabled: true, runs: 200 } } },
  networks: {
    hardhat: { chainId: 31337 },
    localhost: { url: "http://127.0.0.1:8545", chainId: 31337 },
    ...(sepoliaUrl && pk ? { sepolia: { url: sepoliaUrl, accounts: [pk], chainId: 11155111 } } : {}),
  },
};
