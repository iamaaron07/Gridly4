// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title Gridly4 EnergyTradeRegistry
/// @notice Tamper-evident registry of community-to-community energy trade events.
/// @dev Stores only references and hashes. No personal data or meter data goes on-chain:
///      community references are keccak256 hashes of platform community codes and
///      the full agreed terms live in Gridly4's PostgreSQL database (termsHash anchors them).
///      This contract records commercial events; it does not move energy or money.
contract EnergyTradeRegistry {
    enum Status { Accepted, AwaitingVerification, Verified, SettlementPending, Settled, Cancelled, Failed }

    struct TradeRecord {
        bytes32 sellerRef;
        bytes32 buyerRef;
        uint256 energyWh;          // agreed energy in watt-hours
        uint256 priceMicroPerKwh;  // agreed price × 1e6 per kWh (currency handled off-chain)
        bytes32 termsHash;         // SHA-256 of canonical agreed terms
        bytes32 verificationRef;   // hash of latest verification evidence
        uint64 registeredAt;
        uint64 updatedAt;
        Status status;
        bool settled;
        bool settlementSimulated;
        bool exists;
    }

    address public owner;
    mapping(address => bool) public registrars;
    mapping(bytes32 => TradeRecord) private trades;
    uint256 public tradeCount;

    event RegistrarUpdated(address indexed registrar, bool enabled);
    event TradeRegistered(bytes32 indexed tradeId, bytes32 sellerRef, bytes32 buyerRef, uint256 energyWh,
                          uint256 priceMicroPerKwh, bytes32 termsHash);
    event TradeStatusUpdated(bytes32 indexed tradeId, Status fromStatus, Status toStatus, bytes32 evidenceHash);
    event SettlementRecorded(bytes32 indexed tradeId, uint256 amountMicro, bytes32 settlementRef, bool simulated);

    error NotAuthorized();
    error TradeExists();
    error UnknownTrade();
    error InvalidTransition(Status fromStatus, Status toStatus);
    error InvalidInput();

    modifier onlyOwner() {
        if (msg.sender != owner) revert NotAuthorized();
        _;
    }

    modifier onlyRegistrar() {
        if (!registrars[msg.sender]) revert NotAuthorized();
        _;
    }

    constructor() {
        owner = msg.sender;
        registrars[msg.sender] = true;
        emit RegistrarUpdated(msg.sender, true);
    }

    function setRegistrar(address registrar, bool enabled) external onlyOwner {
        registrars[registrar] = enabled;
        emit RegistrarUpdated(registrar, enabled);
    }

    function registerTrade(
        bytes32 tradeId,
        bytes32 sellerRef,
        bytes32 buyerRef,
        uint256 energyWh,
        uint256 priceMicroPerKwh,
        bytes32 termsHash
    ) external onlyRegistrar {
        if (trades[tradeId].exists) revert TradeExists();
        if (energyWh == 0 || priceMicroPerKwh == 0 || sellerRef == buyerRef || termsHash == bytes32(0)) {
            revert InvalidInput();
        }
        trades[tradeId] = TradeRecord({
            sellerRef: sellerRef,
            buyerRef: buyerRef,
            energyWh: energyWh,
            priceMicroPerKwh: priceMicroPerKwh,
            termsHash: termsHash,
            verificationRef: bytes32(0),
            registeredAt: uint64(block.timestamp),
            updatedAt: uint64(block.timestamp),
            status: Status.Accepted,
            settled: false,
            settlementSimulated: false,
            exists: true
        });
        tradeCount += 1;
        emit TradeRegistered(tradeId, sellerRef, buyerRef, energyWh, priceMicroPerKwh, termsHash);
    }

    function _allowed(Status a, Status b) internal pure returns (bool) {
        if (a == Status.Accepted) return b == Status.AwaitingVerification || b == Status.Cancelled;
        if (a == Status.AwaitingVerification) return b == Status.Verified || b == Status.Failed || b == Status.Cancelled;
        if (a == Status.Verified) return b == Status.SettlementPending;
        if (a == Status.SettlementPending) return b == Status.Settled || b == Status.Failed;
        return false;
    }

    function updateStatus(bytes32 tradeId, Status newStatus, bytes32 evidenceHash) external onlyRegistrar {
        TradeRecord storage t = trades[tradeId];
        if (!t.exists) revert UnknownTrade();
        Status old = t.status;
        if (!_allowed(old, newStatus)) revert InvalidTransition(old, newStatus);
        t.status = newStatus;
        t.updatedAt = uint64(block.timestamp);
        if (evidenceHash != bytes32(0)) t.verificationRef = evidenceHash;
        emit TradeStatusUpdated(tradeId, old, newStatus, evidenceHash);
    }

    function recordSettlement(bytes32 tradeId, uint256 amountMicro, bytes32 settlementRef, bool simulated)
        external
        onlyRegistrar
    {
        TradeRecord storage t = trades[tradeId];
        if (!t.exists) revert UnknownTrade();
        if (t.status != Status.Settled || t.settled) revert InvalidTransition(t.status, Status.Settled);
        t.settled = true;
        t.settlementSimulated = simulated;
        t.updatedAt = uint64(block.timestamp);
        emit SettlementRecorded(tradeId, amountMicro, settlementRef, simulated);
    }

    function getTrade(bytes32 tradeId) external view returns (TradeRecord memory) {
        if (!trades[tradeId].exists) revert UnknownTrade();
        return trades[tradeId];
    }
}
