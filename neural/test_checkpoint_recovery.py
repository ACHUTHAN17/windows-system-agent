"""Exercise trainer recovery with isolated, disposable checkpoints."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import torch
import train


class CheckpointRecovery(unittest.TestCase):
    def test_answer_loss_excludes_prompt_and_padding(self):
        tokenizer = train.ByteTokenizer()
        doc = train.as_chat_document("user: Pick A or B.\nassistant: B")
        sample = train.answer_example(doc, tokenizer)
        config = train.Config(context=256, batch_size=1)
        _, labels = train.answer_batch([sample], config, train.random.Random(5))
        kept = labels[labels != -100].tolist()
        self.assertIn(ord("B") + train.BYTE_OFFSET, kept)
        self.assertNotIn(ord("?") + train.BYTE_OFFSET, kept)
        self.assertNotIn(train.PAD, kept)
        self.assertNotIn(ord("P") + train.BYTE_OFFSET, kept)

    def test_penalty_only_targets_first_wrong_verified_byte(self):
        logits = torch.tensor([[[4., 0.], [1., 3.], [0., 4.]]], requires_grad=True)
        penalty, count = train.choice_loss(logits, torch.tensor([[-100, 0, 0]]))
        self.assertEqual(count, 1)
        penalty.backward()
        self.assertLess(logits.grad[0, 1, 0], 0)
        self.assertGreater(logits.grad[0, 1, 1], 0)
        self.assertEqual(logits.grad[0, 0].abs().sum(), 0)
        self.assertEqual(logits.grad[0, 2].abs().sum(), 0)
        self.assertEqual(train.choice_loss(logits, torch.tensor([[-100, 1, 1]]))[1], 0)

    def test_recovery_preserves_the_optimizer_and_sampling_sequence(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            corpus = root / "foundation.txt"
            corpus.write_text("\n\n".join(
                f"User: How do I count to {i}?\nAssistant: Start at one and increment by one each time until you reach {i}."
                for i in range(64)
            ), encoding="utf-8")
            checkpoint = root / "model.pt"
            config = train.Config(context=12, width=16, layers=1, heads=2, batch_size=2, steps=1)
            with patch.multiple(train, ROOT=root, CHECKPOINT=checkpoint, METADATA=root / "meta.json",
                                DEFAULT_CORPORA=(corpus,)):
                train.train(config, 2)
                train.train(config, 2)
                expected = torch.load(checkpoint, weights_only=True)
                previous = checkpoint.with_suffix(".previous.pt")
                backup = previous.read_bytes()
                checkpoint.write_bytes(b"interrupted write in isolated test")
                metadata = train.train(config, 2)
                restored = torch.load(checkpoint, weights_only=True)
                self.assertEqual(metadata["training"]["cumulativeSteps"], 2)
                self.assertEqual(restored["sampler"], expected["sampler"])
                for name, weight in expected["state_dict"].items():
                    torch.testing.assert_close(restored["state_dict"][name], weight, rtol=0, atol=0)
                self.assertEqual(previous.read_bytes(), backup)
                daily = list((root / "daily").glob("*.pt"))
                self.assertEqual(len(daily), 1)
                self.assertEqual(torch.load(daily[0], weights_only=True)["training"]["cumulativeSteps"], 1)
                good = checkpoint.read_bytes()
                with self.assertRaises(ValueError):
                    train.train(config, 0)
                self.assertEqual(checkpoint.read_bytes(), good)
                self.assertEqual(previous.read_bytes(), backup)


if __name__ == "__main__":
    unittest.main()
