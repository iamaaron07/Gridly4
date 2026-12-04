const { expect } = require("chai");
const { ethers } = require("hardhat");

const id = (s) => ethers.keccak256(ethers.toUtf8Bytes(s));
const S = { Accepted: 0, AwaitingVerification: 1, Verified: 2, SettlementPending: 3, Settled: 4, Cancelled: 5, Failed: 6 };

describe("EnergyTradeRegistry", function () {
  let reg, owner, other;
  const trade = id("TRD-1");
  const terms = id("terms");

  beforeEach(async () => {
    [owner, other] = await ethers.getSigners();
    reg = await (await ethers.getContractFactory("EnergyTradeRegistry")).deploy();
  });

  it("registers a trade and emits an event", async () => {
    await expect(reg.registerTrade(trade, id("SELLER"), id("BUYER"), 200000, 6000000, terms))
      .to.emit(reg, "TradeRegistered").withArgs(trade, id("SELLER"), id("BUYER"), 200000, 6000000, terms);
    const t = await reg.getTrade(trade);
    expect(t.energyWh).to.equal(200000n);
    expect(t.status).to.equal(S.Accepted);
    expect(await reg.tradeCount()).to.equal(1n);
  });

  it("rejects duplicates, invalid input and unauthorised callers", async () => {
    await reg.registerTrade(trade, id("A"), id("B"), 1, 1, terms);
    await expect(reg.registerTrade(trade, id("A"), id("B"), 1, 1, terms)).to.be.revertedWithCustomError(reg, "TradeExists");
    await expect(reg.registerTrade(id("x"), id("A"), id("A"), 1, 1, terms)).to.be.revertedWithCustomError(reg, "InvalidInput");
    await expect(reg.registerTrade(id("y"), id("A"), id("B"), 0, 1, terms)).to.be.revertedWithCustomError(reg, "InvalidInput");
    await expect(reg.connect(other).registerTrade(id("z"), id("A"), id("B"), 1, 1, terms))
      .to.be.revertedWithCustomError(reg, "NotAuthorized");
  });

  it("enforces the lifecycle state machine", async () => {
    await reg.registerTrade(trade, id("A"), id("B"), 1, 1, terms);
    await expect(reg.updateStatus(trade, S.Settled, ethers.ZeroHash))
      .to.be.revertedWithCustomError(reg, "InvalidTransition");
    await reg.updateStatus(trade, S.AwaitingVerification, ethers.ZeroHash);
    await expect(reg.updateStatus(trade, S.Verified, id("evidence")))
      .to.emit(reg, "TradeStatusUpdated").withArgs(trade, S.AwaitingVerification, S.Verified, id("evidence"));
    await reg.updateStatus(trade, S.SettlementPending, ethers.ZeroHash);
    await expect(reg.recordSettlement(trade, 1, id("s"), true)).to.be.revertedWithCustomError(reg, "InvalidTransition");
    await reg.updateStatus(trade, S.Settled, ethers.ZeroHash);
    await expect(reg.recordSettlement(trade, 1200000000, id("s"), true))
      .to.emit(reg, "SettlementRecorded").withArgs(trade, 1200000000, id("s"), true);
    const t = await reg.getTrade(trade);
    expect(t.settled).to.equal(true);
    expect(t.settlementSimulated).to.equal(true);
    expect(t.verificationRef).to.equal(id("evidence"));
    await expect(reg.recordSettlement(trade, 1, id("s"), true)).to.be.revertedWithCustomError(reg, "InvalidTransition");
  });

  it("supports cancellation and failure and blocks updates to unknown trades", async () => {
    await reg.registerTrade(trade, id("A"), id("B"), 1, 1, terms);
    await reg.updateStatus(trade, S.Cancelled, ethers.ZeroHash);
    await expect(reg.updateStatus(trade, S.AwaitingVerification, ethers.ZeroHash))
      .to.be.revertedWithCustomError(reg, "InvalidTransition");
    await expect(reg.updateStatus(id("nope"), S.Cancelled, ethers.ZeroHash)).to.be.revertedWithCustomError(reg, "UnknownTrade");
  });

  it("lets the owner manage registrars", async () => {
    await expect(reg.connect(other).setRegistrar(other.address, true)).to.be.revertedWithCustomError(reg, "NotAuthorized");
    await reg.setRegistrar(other.address, true);
    await reg.connect(other).registerTrade(trade, id("A"), id("B"), 1, 1, terms);
    expect(await reg.tradeCount()).to.equal(1n);
  });
});
