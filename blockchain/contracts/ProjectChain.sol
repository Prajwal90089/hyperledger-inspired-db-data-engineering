// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.20;

/// One append-only chain per project. Holds event types and salted hashes only.
contract ProjectChain {
    struct Block {
        bytes32 previousHash;
        bytes32 eventType;
        bytes32 dataHash;
        uint64 occurredAt;
        bytes32 blockHash;
    }

    address public immutable writer;
    bytes32 public immutable projectRef;
    Block[] private blocks;

    event BlockAdded(uint256 indexed index, bytes32 indexed eventType, bytes32 blockHash);

    error NotWriter();
    error UnexpectedIndex(uint256 expected, uint256 actual);

    constructor(address writer_, bytes32 projectRef_, bytes32 dataHash, uint64 occurredAt) {
        writer = writer_;
        projectRef = projectRef_;
        _append(bytes32("GENESIS"), dataHash, occurredAt);
    }

    /// `index` must equal the current height, so a retried transaction can never add a block twice.
    function addBlock(uint256 index, bytes32 eventType, bytes32 dataHash, uint64 occurredAt) external {
        if (msg.sender != writer) revert NotWriter();
        if (index != blocks.length) revert UnexpectedIndex(blocks.length, index);
        _append(eventType, dataHash, occurredAt);
    }

    function height() external view returns (uint256) {
        return blocks.length;
    }

    function getBlock(uint256 index) external view returns (Block memory) {
        return blocks[index];
    }

    function getBlocks(uint256 from, uint256 count) external view returns (Block[] memory page) {
        uint256 end = from + count > blocks.length ? blocks.length : from + count;
        page = new Block[](end > from ? end - from : 0);
        for (uint256 i = 0; i < page.length; i++) page[i] = blocks[from + i];
    }

    function _append(bytes32 eventType, bytes32 dataHash, uint64 occurredAt) private {
        uint256 index = blocks.length;
        bytes32 previousHash = index == 0 ? bytes32(0) : blocks[index - 1].blockHash;
        bytes32 blockHash = keccak256(abi.encode(index, previousHash, eventType, dataHash, occurredAt));
        blocks.push(Block(previousHash, eventType, dataHash, occurredAt, blockHash));
        emit BlockAdded(index, eventType, blockHash);
    }
}
