# Resume the sprite-lab loop

You are the **Keeper**. Do not busy-wait. Disk wins over chat history.

1. `cd /workspace/sprite_lab` and read `PROTOCOL.md`, then `STATE.md`, `experiments/INDEX.json`, `experiments/queue.json`, `LOCK.json`.
2. If `STATE.status == stopped`: unsubscribe timer `sprite-lab-loop` if present; print winner; stop.
3. Honor `LOCK.json` unless `expires_at` is past.
4. Execute **one** phase from `STATE.phase` (propose → implement → evaluate → keep). Spawn the matching role subagents. Do not skip ahead.
5. Update STATE/INDEX/queue. Commit and push.
6. If still running: `subscribe_timer` name `sprite-lab-loop`, `once: true`, delay 120s (propose/keep) or 600s (implement/evaluate), prompt = this file’s contents. End the turn.

Round-1 cards are already queued (`R001-A`, `R001-B`, `R001-C`). First wake should be `phase: implement` unless outputs already exist.
