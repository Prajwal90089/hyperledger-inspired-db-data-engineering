# Private Blockchain Node Setup Guide
### Hyperledger Besu · QBFT · One server · One genesis file · Many project chains

This guide covers installing the tools on a Linux server, getting Besu from GitHub, creating the network **once**, starting the 4 nodes, and connecting the backend and database. It also explains how every project gets its own blockchain under that single genesis file.

> For the full build specification (smart-contract code, database tables, backend flows, acceptance tests), see `BLOCKCHAIN_ARCHITECTURE.md`. This guide is the hands-on node setup.

---

## 1. The architecture in one picture

```
                 ONE genesis.json  (created once, never changed)
                          │
        ┌─────────────────┼─────────────────┬─────────────────┐
        ▼                 ▼                 ▼                 ▼
    Besu node 1       Besu node 2       Besu node 3       Besu node 4
    :30303 / :8545    :30304 / :8546    :30305 / :8547    :30306 / :8548
        └────────── QBFT consensus: the 4 validators agree on every block ──┘
                          │
                          ▼   (smart contracts on this one network)
               ProjectChainFactory  (deployed once)
                 ├── ProjectChain for Project A: [GENESIS block A] → [1] → [2] → ...
                 ├── ProjectChain for Project B: [GENESIS block B] → [1] → ...
                 └── ProjectChain for Project C: [GENESIS block C] → ...
                          ▲
                          │ JSON-RPC on 127.0.0.1:8545 (ethers.js)
                   Your backend ─────────► Your database (the real data)
```

### Two different kinds of "genesis". Don't mix them up.

| | **Network genesis** (`genesis.json`) | **Project genesis block** |
|---|---|---|
| What it is | The settings file that starts the whole Besu network | The first block inside one project's chain contract |
| How many | **Exactly one**, for the whole system | **One per project** |
| Created | Once, during setup (section 5) | Automatically, each time a user creates a project |
| Contains | Chain ID, validators, block time, free-gas settings | The project ID and the hash of the project's details |
| Can change? | **Never** after launch (a new file = a new, empty chain) | No. It is permanent on the chain |

**What happens when a user creates a project:**
1. Your backend saves the project in the database.
2. The backend calls `ProjectChainFactory.createProjectChain(projectId, genesisHash)`.
3. This deploys a new `ProjectChain` contract, and its constructor writes that project's **genesis block**.
4. Later records are added as blocks to that project's chain, each one linked to the block before it.

**No new node, no new genesis file and no new server process are created for a project.** The same 4 nodes serve every project, which is why this scales on one machine.

### Why it's free
The network genesis sets `zeroBaseFee: true`, and every node runs with `min-gas-price=0`. Transactions cost no ETH. Your only cost is the server.

### Performance (for planning)
- You choose the block time; this guide uses **2 seconds**. Blocks are **final immediately**, with no forks and no confirmations to wait for.
- Throughput depends on your hardware. A private Besu network typically handles **tens to hundreds of transactions per second**. **Load-test on your own server** (section 10) to get your real number.

---

## 2. What you need on the Linux server

| Tool | Version | Why |
|---|---|---|
| Linux | Ubuntu 22.04 / 24.04 LTS (or RHEL 9) | Host OS |
| **Java JDK** | **25 or later** (current Besu releases require it) | Besu runs on Java |
| **Hyperledger Besu** | Latest stable release from GitHub | The blockchain node software |
| git, curl, tar, unzip | Any recent | Downloading and building |
| **Node.js** | 20 LTS or later | Hardhat (deploys contracts) and your backend |
| **Database** | e.g. PostgreSQL 16 | Stores the real project data |
| chrony | Any | Accurate time, which QBFT needs |

There is **no Docker** and **no Kubernetes**. Each node is a normal Linux service managed by systemd.

Recommended hardware for this setup: 8+ CPU cores, 32+ GB RAM and SSD storage on RAID. Your server (12 cores, 128 GB RAM, 7.5 TB) is more than enough.

---

## 3. Install the base tools

```bash
# Ubuntu
sudo apt update
sudo apt install -y git curl tar unzip jq chrony
sudo systemctl enable --now chrony

# Java JDK 25 (Eclipse Temurin). If the version isn't in your distro yet,
# download it from https://adoptium.net and unpack it to /opt/java instead.
sudo apt install -y wget apt-transport-https gpg
wget -qO - https://packages.adoptium.net/artifactory/api/gpg/key/public | sudo gpg --dearmor -o /usr/share/keyrings/adoptium.gpg
echo "deb [signed-by=/usr/share/keyrings/adoptium.gpg] https://packages.adoptium.net/artifactory/deb $(. /etc/os-release && echo $VERSION_CODENAME) main" \
  | sudo tee /etc/apt/sources.list.d/adoptium.list
sudo apt update && sudo apt install -y temurin-25-jdk
java -version          # must show 25 or later

# Node.js 20 LTS
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt install -y nodejs
node -v

# PostgreSQL (skip if your database is already installed)
sudo apt install -y postgresql
```

---

## 4. Get Besu from GitHub

Besu's official repository is **https://github.com/besu-eth/besu** (the old `hyperledger/besu` links now redirect there).

### Option A: Download a release (recommended)

1. Open **https://github.com/besu-eth/besu/releases** and choose the latest **stable** release (not an `-RC` release candidate).
2. Copy the link to its `besu-<version>.tar.gz` file and the sha256 checksum listed in the release notes.

```bash
BESU_VERSION=<version from the releases page>
cd /tmp
curl -LO "<tar.gz link copied from the release page>"
echo "<sha256 from the release page>  besu-${BESU_VERSION}.tar.gz" | sha256sum -c -   # must print OK
sudo tar -xzf besu-${BESU_VERSION}.tar.gz -C /opt
sudo ln -sfn /opt/besu-${BESU_VERSION} /opt/besu
echo 'export PATH=/opt/besu/bin:$PATH' | sudo tee /etc/profile.d/besu.sh
source /etc/profile.d/besu.sh
besu --version
```

### Option B: Clone and build from source

```bash
cd /opt/src    # any build folder
git clone --recursive https://github.com/besu-eth/besu.git
cd besu
git checkout <release tag, e.g. the latest stable version>
./gradlew installDist
sudo rm -rf /opt/besu && sudo cp -r build/install/besu /opt/besu
/opt/besu/bin/besu --version
```

Always build from a **release tag**, never from `main`.

Record the version you installed:

```bash
sudo mkdir -p /srv/qbft
besu --version | sudo tee /srv/qbft/VERSIONS.txt
```

---

## 5. Create the network: ONE genesis file (do this only once)

### 5.1 Create the service user and folders

```bash
sudo useradd --system --home /srv/qbft --shell /usr/sbin/nologin besu
sudo mkdir -p /srv/qbft/{node1,node2,node3,node4}/data
cd /srv/qbft
```

### 5.2 Write `qbftConfigFile.json`

```json
{
  "genesis": {
    "config": {
      "chainId": 20261210,
      "berlinBlock": 0,
      "londonBlock": 0,
      "zeroBaseFee": true,
      "qbft": {
        "blockperiodseconds": 2,
        "emptyblockperiodseconds": 60,
        "epochlength": 30000,
        "requesttimeoutseconds": 4
      }
    },
    "nonce": "0x0",
    "timestamp": "0x0",
    "gasLimit": "0x1C9C380",
    "difficulty": "0x1",
    "mixHash": "0x63746963616c2062797a616e74696e65206661756c7420746f6c6572616e6365",
    "coinbase": "0x0000000000000000000000000000000000000000",
    "alloc": {}
  },
  "blockchain": {
    "nodes": { "generate": true, "count": 4 }
  }
}
```

| Setting | Meaning |
|---|---|
| `chainId` | Your network's ID. Pick a unique number once and never change it |
| `londonBlock: 0` + `zeroBaseFee: true` | Free gas |
| `blockperiodseconds: 2` | One block every 2 s while there are transactions |
| `emptyblockperiodseconds: 60` | At most one empty block per minute, which saves disk |
| `difficulty 0x1` and the `mixHash` value | Required by QBFT. Keep them exactly as shown |
| `alloc: {}` | No pre-funded accounts are needed, because gas is free |

Do not copy the example accounts or private keys from the Besu tutorials. They are public.

### 5.3 Generate the genesis file and the 4 node keys

```bash
besu operator generate-blockchain-config \
  --config-file=qbftConfigFile.json --to=networkFiles --private-key-file-name=key
cp networkFiles/genesis.json /srv/qbft/genesis.json

# Give each node its own key
i=1; for d in $(ls networkFiles/keys | sort); do
  cp networkFiles/keys/$d/key networkFiles/keys/$d/key.pub node$i/data/
  echo "node$i validator address: $d" >> VERSIONS.txt
  i=$((i+1)); done

sudo chown -R besu:besu /srv/qbft
sudo chmod 600 /srv/qbft/node*/data/key
```

- `genesis.json` now lists the 4 validators. This is **the single genesis file for the whole system**.
- Each node's **enode URL** is `enode://<key.pub contents without 0x>@127.0.0.1:<p2p port>`. You need all four in the next step.
- **Back up `networkFiles/` to offline storage, then delete it from the server.**

---

## 6. Configure and start the 4 nodes

### 6.1 Ports

| Node | P2P port | RPC port |
|---|---|---|
| node1 | 30303 | 8545 |
| node2 | 30304 | 8546 |
| node3 | 30305 | 8547 |
| node4 | 30306 | 8548 |

### 6.2 `/srv/qbft/permissions_config.toml` (shared by all nodes)

```toml
nodes-allowlist=[
  "enode://<NODE1_PUB>@127.0.0.1:30303",
  "enode://<NODE2_PUB>@127.0.0.1:30304",
  "enode://<NODE3_PUB>@127.0.0.1:30305",
  "enode://<NODE4_PUB>@127.0.0.1:30306"
]
accounts-allowlist=[
  "<DEPLOYER_ADDRESS>",
  "<WRITER_ADDRESS>"
]
```

Only the listed nodes can join, and only the listed accounts (your backend's) can send transactions.

### 6.3 `/srv/qbft/nodeN/config.toml`

Example for **node1**. For the other nodes, change the paths, the two ports and `bootnodes`, which always lists the **other three** nodes.

```toml
data-path="/srv/qbft/node1/data"
genesis-file="/srv/qbft/genesis.json"      # the SAME file for all 4 nodes
profile="ENTERPRISE"

p2p-host="127.0.0.1"
p2p-port=30303
bootnodes=[
  "enode://<NODE2_PUB>@127.0.0.1:30304",
  "enode://<NODE3_PUB>@127.0.0.1:30305",
  "enode://<NODE4_PUB>@127.0.0.1:30306"
]

rpc-http-enabled=true
rpc-http-host="127.0.0.1"
rpc-http-port=8545
rpc-http-api=["ETH","NET","WEB3","QBFT","PERM"]
host-allowlist=["localhost","127.0.0.1"]

min-gas-price=0

permissions-nodes-config-file-enabled=true
permissions-nodes-config-file="/srv/qbft/permissions_config.toml"
permissions-accounts-config-file-enabled=true
permissions-accounts-config-file="/srv/qbft/permissions_config.toml"
```

### 6.4 Run each node as a systemd service

`/etc/systemd/system/besu@.service`:

```ini
[Unit]
Description=Besu QBFT validator node %i
After=network-online.target time-sync.target
Wants=network-online.target

[Service]
User=besu
Group=besu
Environment=BESU_OPTS=-Xmx8g
ExecStart=/opt/besu/bin/besu --config-file=/srv/qbft/node%i/config.toml
Restart=always
RestartSec=5
LimitNOFILE=65536

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now besu@1 besu@2 besu@3 besu@4
systemctl status besu@1
journalctl -u besu@1 -f        # watch the logs
```

The nodes start automatically when the server boots, and systemd restarts any node that crashes.

---

## 7. Check that the network works

```bash
rpc() { curl -s -X POST -H "Content-Type: application/json" \
  --data "{\"jsonrpc\":\"2.0\",\"method\":\"$1\",\"params\":$2,\"id\":1}" http://127.0.0.1:${3:-8545}; echo; }

rpc qbft_getValidatorsByBlockNumber '["latest"]'   # 4 validator addresses
rpc net_peerCount '[]'                              # "0x3" (connected to the other 3)
rpc eth_blockNumber '[]'                            # run twice; the number must go up
rpc eth_gasPrice '[]'                               # "0x0" = free
rpc eth_chainId '[]'                                # "0x135295a" = 20261210
```

**Fault test:** run `sudo systemctl stop besu@4`. Blocks must keep coming, because 4 validators tolerate 1 node being down. Then run `sudo systemctl start besu@4`.

---

## 8. Connect your project code (pulled from GitHub)

Keep the blockchain part of your application in **your own Git repository**, for example:

```
your-app/
├── blockchain/
│   ├── contracts/ProjectChain.sol
│   ├── contracts/ProjectChainFactory.sol
│   ├── test/ProjectChain.test.js
│   ├── scripts/deployFactory.js
│   └── hardhat.config.js
├── backend/
└── network/                  # templates only: qbftConfigFile.json, config.toml templates, besu@.service
```

**Never commit** `genesis.json` keys, `nodeN/data/key`, `.env` files or wallet private keys. Add them to `.gitignore`.

On the server:

```bash
cd /opt/apps
git clone https://github.com/<your-org>/your-app.git
cd your-app/blockchain
npm ci
npx hardhat test                                         # contracts must pass
DEPLOYER_KEY_FILE=/etc/your-app/deployer.key \
  npx hardhat run scripts/deployFactory.js --network besu # ONE time only
```

The factory address is saved to `deployments/besu.json`. Give it to the backend as `FACTORY_ADDRESS`.

To update later: run `git pull`, then `npm ci`, and restart the backend. **Never redeploy the factory**; that would create a second, empty registry of projects.

---

## 9. How the backend and the database connect

The database **never** talks to Besu directly. The backend sits between them:

```
User → Backend API ──► Database   (full project data, records, status)
              │
              └──────► Besu node1 http://127.0.0.1:8545   (fallback 8546)
                         via ethers.js, gasPrice: 0, one transaction queue
```

1. **Create project:** save it to the DB → compute `genesisHash = keccak256(project details)` → call `factory.createProjectChain(...)` → store the returned chain address and transaction hash in the DB.
2. **Add record:** save it to the DB → compute `dataHash` → call `chain.addBlock(...)` → store the block index, block hash and transaction hash in the DB.
3. **Verify:** recompute the hash from the DB data and compare it with the hash on-chain. If they differ, someone changed the database.

The exact code, tables and rules are in `BLOCKCHAIN_ARCHITECTURE.md`, sections 6–8.

---

## 10. Operations

### Backups
If the server goes down, the network stops, but the data stays on disk and the nodes continue from where they stopped when the server comes back. Protect against disk loss and mistakes:

```bash
# Daily: copy one node's data while the other 3 keep the network running
sudo systemctl stop besu@4
sudo rsync -a /srv/qbft/node4/data/ /backup/besu/node4-data-$(date +%F)/
sudo systemctl start besu@4
```

- Keep **offline** copies of `genesis.json`, every node's `key`, all `config.toml` files, `permissions_config.toml`, the wallet keys (encrypted) and `deployments/besu.json`.
- Back up the **database** on the same schedule. The chain proves the data; the database holds it.
- Dated folders give you restore points. The chain itself never overwrites history.
- Test a restore regularly.

### Monitoring
Watch for: block number not increasing, `net_peerCount` below `0x3`, any `besu@N` service not running, and disk space below 20%.

### Load test
Send a few thousand `addBlock` transactions from a test script and measure transactions per second before go-live.

### Upgrading Besu
One node at a time: stop it, install the new version (section 4), start it, and wait until it has caught up before moving to the next node.

### Adding a validator node later
Start a 5th node with its own key and add its enode to `permissions_config.toml`. Then call `qbft_proposeValidatorVote ["<new address>", true]` on each existing validator. Tolerating 2 failed nodes needs 7 validators (the rule is 3f + 1).

---

## 11. Quick checklist

- [ ] Java 25+, Besu, Node.js and the database are installed
- [ ] Besu was downloaded from `github.com/besu-eth/besu` and its checksum verified
- [ ] **One** `genesis.json` was generated, backed up and is shared by all 4 nodes
- [ ] 4 systemd services are running; validators = 4, peers = 3, gas price = 0
- [ ] Besu listens only on 127.0.0.1
- [ ] Contracts pass their tests; the factory is deployed **once**
- [ ] Creating a project writes its genesis block, and the hashes in the DB match the chain
- [ ] Backups are running, and a restore has been tested
