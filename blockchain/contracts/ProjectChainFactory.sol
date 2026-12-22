// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.20;

import "./ProjectChain.sol";

/// Deployed once. Creates and registers one ProjectChain per project.
contract ProjectChainFactory {
    address public immutable writer;
    mapping(bytes32 => address) public chainOf;
    uint256 public total;

    event ProjectChainCreated(bytes32 indexed projectRef, address chain);

    error NotWriter();
    error AlreadyExists(address chain);

    constructor() {
        writer = msg.sender;
    }

    function createProjectChain(bytes32 projectRef, bytes32 dataHash, uint64 occurredAt) external returns (address chain) {
        if (msg.sender != writer) revert NotWriter();
        if (chainOf[projectRef] != address(0)) revert AlreadyExists(chainOf[projectRef]);
        chain = address(new ProjectChain(writer, projectRef, dataHash, occurredAt));
        chainOf[projectRef] = chain;
        total++;
        emit ProjectChainCreated(projectRef, chain);
    }
}
