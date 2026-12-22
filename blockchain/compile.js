// Compiles the contracts and writes ABI + bytecode for the backend.
const fs = require("fs"), path = require("path"), solc = require("solc");
const dir = path.join(__dirname, "contracts"), out = path.join(__dirname, "../backend/enhancex/contracts");
const sources = Object.fromEntries(fs.readdirSync(dir).map((f) => [f, { content: fs.readFileSync(path.join(dir, f), "utf8") }]));
const result = JSON.parse(solc.compile(JSON.stringify({
  language: "Solidity", sources,
  // london matches genesis.json: newer targets emit opcodes this network does not have.
  settings: { evmVersion: "london", optimizer: { enabled: true, runs: 200 }, outputSelection: { "*": { "*": ["abi", "evm.bytecode.object"] } } },
})));
const errors = (result.errors || []).filter((e) => e.severity === "error");
if (errors.length) { console.error(errors.map((e) => e.formattedMessage).join("\n")); process.exit(1); }
for (const file of Object.keys(sources)) for (const [name, c] of Object.entries(result.contracts[file]))
  fs.writeFileSync(path.join(out, name + ".json"), JSON.stringify({ abi: c.abi, bytecode: "0x" + c.evm.bytecode.object }, null, 1) + "\n");
console.log("Compiled", Object.keys(sources).join(", "));
