"""Access to the private Besu network. Only the backend uses this."""
import json
from pathlib import Path

from eth_account import Account
from eth_utils import keccak
from web3 import HTTPProvider, Web3
from web3.middleware import ExtraDataToPOAMiddleware

from .config import settings

ARTIFACTS = Path(__file__).parent / "contracts"
NO_ADDRESS = "0x" + "00" * 20


def artifact(name: str) -> dict:
    return json.loads((ARTIFACTS / f"{name}.json").read_text())


def project_ref(project_id: str) -> bytes:
    return keccak(project_id.encode())


class Chain:
    def __init__(self):
        s = settings()
        self.w3 = None
        for url in s.chain_rpc_urls.split(","):
            w3 = Web3(HTTPProvider(url.strip(), request_kwargs={"timeout": 5}))
            if w3.is_connected():
                self.w3 = w3
                break
        if self.w3 is None:
            raise ConnectionError("No Besu node is reachable")
        self.w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)
        self.factory_address = s.chain_factory_address
        self.chain_abi = artifact("ProjectChain")["abi"]

    def account(self):
        return Account.from_key(settings().chain_writer_key_file.read_text().strip())

    def factory(self):
        if not self.factory_address:
            raise RuntimeError("EX_CHAIN_FACTORY_ADDRESS is not set. Run: enhancex-admin deploy-factory")
        return self.w3.eth.contract(address=self.factory_address, abi=artifact("ProjectChainFactory")["abi"])

    def submit(self, calls: list, gas: int) -> list[str]:
        """Sends transactions together, so many fit in one block. Gas is fixed because later calls depend on earlier ones."""
        acct, chain_id = self.account(), self.w3.eth.chain_id
        nonce = self.w3.eth.get_transaction_count(acct.address, "pending")
        out = []
        for i, call in enumerate(calls):
            tx = call.build_transaction({"from": acct.address, "gasPrice": 0, "nonce": nonce + i, "chainId": chain_id, "gas": gas})
            out.append(Web3.to_hex(self.w3.eth.send_raw_transaction(acct.sign_transaction(tx).raw_transaction)))
        return out

    def confirm(self, tx_hash: str) -> dict | None:
        receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=60, poll_latency=0.3)
        return receipt if receipt["status"] == 1 else None

    def deploy_factory(self) -> str:
        a = artifact("ProjectChainFactory")
        receipt = self.confirm(self.submit([self.w3.eth.contract(abi=a["abi"], bytecode=a["bytecode"]).constructor()], 5_000_000)[0])
        if not receipt:
            raise RuntimeError("The factory could not be deployed")
        return receipt["contractAddress"]

    def project_address(self, project_id: str) -> str | None:
        address = self.factory().functions.chainOf(project_ref(project_id)).call()
        return None if address == NO_ADDRESS else address

    def create_call(self, project_id: str, data_hash: str, occurred_at: int):
        return self.factory().functions.createProjectChain(project_ref(project_id), bytes.fromhex(data_hash[2:]), occurred_at)

    def block_call(self, address: str, index: int, event: str, data_hash: str, occurred_at: int):
        return self.contract(address).functions.addBlock(index, event.encode().ljust(32, b"\0"), bytes.fromhex(data_hash[2:]), occurred_at)

    def contract(self, address: str):
        return self.w3.eth.contract(address=address, abi=self.chain_abi)

    def height(self, address: str) -> int:
        return self.contract(address).functions.height().call()

    def tip(self, address: str) -> tuple[int, str]:
        """How many blocks there are, and the hash of the newest, which stands for all of them."""
        n = self.height(address)
        return n, "0x" + bytes(self.contract(address).functions.getBlocks(n - 1, 1).call()[0][4]).hex()

    def block_hashes(self, address: str) -> list[str]:
        out, page = [], 200
        while True:
            rows = self.contract(address).functions.getBlocks(len(out), page).call()
            out += ["0x" + bytes(r[4]).hex() for r in rows]
            if len(rows) < page:
                return out
