---
title: "Adaptive π/4-DQPSK in a hub-scheduled SDR network"
date: 2026-12-08
tags: [dsp, hardware, sdr]
cover: /covers/hubnet-sdr-adaptive-modulation.svg
summary: Team Nexus built a star network of software-defined radios with an elected hub, a TDMA uplink, end-to-end encrypted chat and per-link choice between DBPSK and π/4-DQPSK. This post covers the design, the simulated and measured results, and the limits.
draft: true
---

Team Nexus built this for the third-semester Communication Design Project (EN2130) at the University of Moratuwa. It is a network of software-defined radios (ANT-SDR E200, PlutoSDR-compatible) driven from GNU Radio. Any number of nodes share one FDD channel pair. One node is elected hub and schedules everyone else's transmissions. Chat, files and voice notes are end-to-end encrypted, and the hub chooses the modulation for every link separately. This post describes release r7.2, which adds π/4-DQPSK to a DBPSK network. The code is in [rivija21/hubnet-sdr](https://github.com/rivija21/hubnet-sdr).

## Network

- **Topology:** a star. The hub transmits continuously on the downlink and grants the uplink in time slots.
- **Radio settings:** a 1 MS/s sample rate and an FDD pair at 910.2 MHz and 915.2 MHz.
- **Election:** every node runs the same program. If the hub disappears, another node takes over.
- **Application:** pairwise encrypted chat, a group conversation for all nodes, files, voice notes and a Snakes & Ladders game.
- **Hub visibility:** the hub relays private conversations without being able to read them. It is a member of the group, so it can read group messages.

## MAC layer

I designed and implemented the MAC layer, including the deficit round-robin (DRR) scheduler. The rest of the system is team work.

- The hub sends a map (MAP) every 200 ms that lists the grants for the next uplink slots.
- Grants are sized in byte-equivalents of 32 samples, so one scheduler serves both modulations.
- DRR hands out whole data frames per member at that member's uplink cost: 322 byte-equivalents at DBPSK, 168 at π/4-DQPSK.
- A grant carries the modulation of the payload frames in its burst. Contention minislots and the ranging window always use DBPSK.

```text title="airtime in byte-equivalents (calculated)"
airtime(len, mod) = 12 + ceil(len * spb(mod) / 32)     spb = 32 (DBPSK), 16 (QPSK)
MAC frame cost    = airtime + 2
full data frame   = 322 (DBPSK, 10.3 ms)   168 (QPSK, 5.4 ms)
```

## Modem

Every symbol is a phase step from the previous one, so DBPSK and π/4-DQPSK share one phase accumulator, one pulse and one receiver structure.

| | DBPSK | π/4-DQPSK |
|---|---|---|
| Bits per symbol | 1 | 2 (Gray) |
| Payload rate at 250 kBd | 250 kb/s | 500 kb/s |
| Samples per payload byte | 32 | 16 |

The PHY header of every frame is always DBPSK and carries the payload modulation in its top two bits. Every receiver therefore finds every frame and learns how to read it. MAPs, burst headers and ranging are also always DBPSK, so joining, timing and failover do not depend on the link quality.

From theory and checked against the modem in simulation, π/4-DQPSK loses a 322-byte frame with probability about 10⁻⁶ at 18 dB, 0.2 % at 16 dB, 2.4 % at 15 dB and 16 % at 14 dB. DBPSK needs about 10 dB for the same loss.

## Adaptation

The hub decides per member and per direction, from the measured SNR and a frame-loss guard.

```text title="adaptation rule (defaults)"
DBPSK -> QPSK   smoothed SNR >= 18 dB, not in a loss hold, QPSK loss <= 5 %
QPSK -> DBPSK   smoothed SNR < 15 dB, or QPSK loss > 10 % over 20+ frames
loss hold       10 s, doubling per repeat failure up to 160 s
broadcast       QPSK only if every member's downlink is QPSK
```

The 3 dB gap between the thresholds prevents flapping. The loss guard catches what the SNR estimate cannot see, such as interference or a clipping receiver. A weak node stays on DBPSK while the others run at twice the rate.

## Security

Private conversations use Noise KK sessions with ChaCha20-Poly1305. Group frames are signed with Ed25519, so no member can write in another member's name. The modulation is not a security property.

## Results

**Simulation** (frame-level simulator at 25 dB, DBPSK against adaptive):

| Test | DBPSK | Adaptive |
|---|---|---|
| Member to member goodput, 3 nodes | 160 kb/s | 320 kb/s |
| Hub to member goodput | 173 kb/s | 369 kb/s |
| Group file, 300 kB to 3 receivers | 146 kb/s | 242 kb/s |
| Links on π/4-DQPSK after joining | n/a | 0.9 s |
| Fade to 13.5 dB mid-transfer | n/a | DBPSK 0.3 to 1.4 s later, QPSK 0.4 s after recovery |

**Measured on the E200s:**

| Quantity | Value |
|---|---|
| Average SNR | 23.3 dB |
| Throughput | about 390 kb/s |
| π/4-DQPSK frame losses begin | node about 2 m from the hub |

The adaptive behaviour was also exercised with the real GNU Radio node block over ZMQ (GNU Radio 3.10.9) and through the real modem in a sample-level simulator.

## Limits

- **No forward error correction.** π/4-DQPSK needs several dB more SNR than DBPSK for the same loss.
- **Thresholds come from AWGN theory and simulation.** Phase noise, IQ imbalance and PA compression enter the SNR estimate as noise, and the loss guard handles the rest. The SNR at which losses began on the E200s is not reported here.
- **MAC control is not authenticated.** A node that forges a member's report could misstate its downlink SNR and force a link to π/4-DQPSK, where it loses frames, or hold the broadcast at DBPSK. Data stays encrypted and verified.
- **Idle members report late.** An idle member is heard every 5 s, so a downlink change can be reported that late.
- **Group keys rotate only on restart,** and chat history is stored in plaintext on disk.

## Credits

- Platform: [GNU Radio](https://www.gnuradio.org/).
- Cryptography: the [cryptography](https://cryptography.io/) library, the [Noise Protocol Framework](https://noiseprotocol.org/) and Ed25519 as specified in [RFC 8032](https://www.rfc-editor.org/rfc/rfc8032).
- Module lecturers: Professor Tharaka Samarasinghe and Dr Kasun Hemachandra.
- My own work: the MAC layer and its DRR scheduler. Everything else was built by the team.
