# AchLLM-Neural: CPU-first training pipeline

AchLLM-Neural is an optional decoder-only byte transformer that starts from random weights. It is separate from the current n-gram baseline and never replaces it automatically. It uses distinct begin/end byte tokens and explicit system, user, and assistant turns so its training format matches chat inference. A neural checkpoint is eligible for testing only after it records validation and held-out loss from a document-level split.

## Data boundary

The trainer reads only the declared local foundation and chat/code corpus files. Those corpus files already carry source and licence records in `models/seed-data/manifest.jsonl`. It does not scrape arbitrary pages, ingest browser history, read credentials, or train on private chats without explicit donation consent.

## Local or server install

```bash
python3 -m venv ~/.local/share/achllm-neural
~/.local/share/achllm-neural/bin/pip install --upgrade pip
~/.local/share/achllm-neural/bin/pip install -r neural/requirements.txt
~/.local/share/achllm-neural/bin/python neural/train.py --steps 200
```

The default model is deliberately small (about hundreds of thousands of parameters) and CPU-safe. It validates the full path: training, held-out evaluation, atomic checkpoint write, and loopback-only inference. It is not expected to provide general chat quality.

To run restartable continuous micro-training while the host is available:

```bash
mkdir -p ~/.config/systemd/user
cp deploy/seed-lm/winagent-neural-*.service ~/.config/systemd/user/
cp deploy/seed-lm/winagent-achllm-telemetry.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now winagent-neural-trainer.service
systemctl --user enable --now winagent-achllm-telemetry.service
```

The supplied user service runs one serial, one-step CPU micro-cycle every three seconds, evaluates every twentieth cycle, runs at reduced process priority, and is capped at 90% CPU and 90% RAM (with early memory pressure at 85%). Cycles never overlap. A separate low-priority telemetry service refreshes the public status document every three seconds. The live dashboard distinguishes active training/evaluation from the short rate-limited interval between them, and only animates paths during actual compute.

After the first checkpoint succeeds, start its private test endpoint:

```bash
systemctl --user enable --now winagent-neural-llm.service
curl http://127.0.0.1:8092/v1/models
```

The endpoint binds only to `127.0.0.1`. It is intentionally not exposed publicly or connected to system-tool execution. The free host can pause or stop after its runtime limit, so the service resumes rather than providing a literal 24/7 guarantee.

Create a reviewable direct-checkpoint chat report after each meaningful training phase:

```bash
~/.local/share/achllm-neural/bin/python neural/eval_chat.py
```

This records the real completions in `models/achllm-neural/chat-evaluation.json`. It detects obvious collapsed output such as repeated characters or words, but does **not** invent a benchmark score or promote the checkpoint. Promotion requires independently measured held-out chat, code, safety, and tool-use evaluation, the data/loss gates below, and an explicit review decision.

## Chat reliability gate

The public AchLLM chat service uses a small reviewed technical foundation and attributable retrieval from the licensed local corpus while the neural model is immature. It will not surface neural generations until the checkpoint has at least 3,000 training documents, validation loss at or below 2.0, held-out loss at or below 2.2, and an independent chat evaluation that explicitly marks the checkpoint eligible. Until then, unknown questions receive an honest limitation instead of a fabricated answer.

For testing, the authenticated chat surfaces always expose three choices: **AchLLM Auto**, **AchLLM Reliable**, and **AchLLM Neural**. Auto answers supported questions from the available evidence. Open-ended generation becomes eligible after the checkpoint passes the independent quality gate. Direct Neural is intentionally available for inspecting the live checkpoint and labels every response as experimental.

## Replaying training data and daily saves

The CPU trainer resumes its decoder and optimizer after every successful cycle. With 16 steps and both replay pools populated, four steps use retrieved question–answer pairs and two use computed game-theory payoff exercises. These steps use causal next-byte prediction with the loss limited to the assistant answer. The other ten steps sample the existing training corpus. Evaluation documents are excluded from replay. The same transformer and vocabulary output layer serve direct generation on the server.

Daily recovery files are stored in `models/achllm-neural/daily/YYYY-MM-DD.pt`. The first completed cycle of each UTC day creates an independent copy. The latest 14 daily files are retained alongside the current and previous cycle saves. These snapshots share the server disk.

## Eight-week basic conversation target

- Weeks 1–2: measure wall-clock updates per second and direct-checkpoint replies. Practice short conversations, explicit uncertainty, requests for clarification, and names supplied in context. Record wrong verified payoff choices as correction counts.
- Weeks 3–4: review failures by intent. Add independently written training paraphrases and short two-turn exchanges for weak categories. Keep the evaluation questions outside training.
- Weeks 5–6: test unseen names, ambiguous references and questions about missing information. Review confident unsupported claims separately from harmless wording differences. Compare with an earlier checkpoint on the same prompts.
- Weeks 7–8: run a fresh, manually graded 50-prompt test across greetings, identity, clarification, contextual recall and uncertainty. Target at least 45 appropriate replies and zero fabricated answers on the missing-information subset in two successive weekly evaluations. This is a release target, not evidence that it has been achieved.

The six automated wording checks are regression signals. Review the actual replies before judging correctness. Numerical training choices have an objective answer, so the trainer adds a bounded loss for predicting the wrong next byte in a verified choice. Open-ended chat learns from authored answers. The trainer does not treat its own generated text as ground truth.
