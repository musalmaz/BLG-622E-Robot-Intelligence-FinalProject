"""Robometer-4B (arXiv 2603.02115, Apache-2.0; robometer/robometer @352d160, HF revision beef63b) without its training dependencies:
Qwen3-VL-4B + progress (10 bins) and success heads read at a <|prog_token|> after every frame. Prompt, image handling and heads follow
robometer/data/collators/rbm_heads.py and robometer/models/{rbm,heads}.py. The language model is causal, so the outputs at frame k depend
only on frames 0..k: one pass over an episode gives the prediction at every push round.
Environment: ~/musa_work/robometer (weights/, proc/, env/)."""
import json
import os

import torch
import torch.nn as nn
from safetensors import safe_open
from transformers import AutoProcessor, Qwen3VLModel
from transformers.models.qwen3_vl.configuration_qwen3_vl import Qwen3VLConfig

ROOT = os.path.expanduser("~/musa_work/robometer")
PROMPT = ("The task for the robot is '{}'. Given the trajectory video, predict the task progress at each frame, how far along the robot is "
          "towards completing the task, a float between 0 and 1, where 0 is the starting state and 1 is when the task is completed. If the "
          "robot is not performing the same task, predict 0 progress.")
TOKENS = ["<|split_token|>", "<|reward_token|>", "<|pref_token|>", "<|sim_token|>", "<|prog_token|>"]


def head(d, n):
    return nn.Sequential(nn.Linear(d, d // 2), nn.LayerNorm(d // 2), nn.GELU(), nn.Dropout(0.1), nn.Linear(d // 2, n))


class Robometer(nn.Module):
    def __init__(self, device="cpu", dtype=torch.float32):
        super().__init__()
        self.proc = AutoProcessor.from_pretrained(f"{ROOT}/proc")
        for t in TOKENS:
            if t not in self.proc.tokenizer.get_vocab():
                self.proc.tokenizer.add_special_tokens({"additional_special_tokens": [t]}, replace_additional_special_tokens=False)
        self.tok = self.proc.tokenizer.convert_tokens_to_ids("<|prog_token|>")
        cfg = Qwen3VLConfig.from_pretrained(f"{ROOT}/weights")
        assert len(self.proc.tokenizer) == cfg.text_config.vocab_size, (len(self.proc.tokenizer), cfg.text_config.vocab_size)
        cfg._attn_implementation = "sdpa"
        with torch.device("meta"):
            self.model = Qwen3VLModel(cfg)
            self.progress_head, self.success_head = head(cfg.text_config.hidden_size, 10), head(cfg.text_config.hidden_size, 1)
        sd = {}
        for f in sorted(set(json.load(open(f"{ROOT}/weights/model.safetensors.index.json"))["weight_map"].values())):
            with safe_open(f"{ROOT}/weights/{f}", "pt") as s:
                for k in s.keys():
                    if not k.startswith(("similarity_head", "preference_head", "frame_pool_attn")):
                        sd[k] = s.get_tensor(k).to(device, dtype)
        miss, extra = self.load_state_dict(sd, strict=False, assign=True)
        assert not miss and not extra, (miss[:5], extra[:5])
        # non-persistent buffers were created on the meta device
        from transformers.models.qwen3_vl import modeling_qwen3_vl as M
        self.model.language_model.rotary_emb = M.Qwen3VLTextRotaryEmbedding(cfg.text_config).to(device)
        vc = cfg.vision_config
        self.model.visual.rotary_pos_emb = M.Qwen3VLVisionRotaryEmbedding(vc.hidden_size // vc.num_heads // 2).to(device)
        assert not [n for n, b in self.named_buffers() if b.is_meta]
        self.device = device
        self.eval()

    @torch.inference_mode()
    def forward(self, frames, task):
        """frames: PIL images in time order -> (progress [T] in 0..1, success probability [T])"""
        im = [f.convert("RGB").resize((round(f.width / 32) * 32, round(f.height / 32) * 32)) for f in frames]
        content = [{"type": "text", "text": PROMPT.format(task)}]
        for i in im:
            content += [{"type": "image", "image": i}, {"type": "text", "text": "<|prog_token|>"}]
        text = self.proc.apply_chat_template([{"role": "user", "content": content}], tokenize=False, add_vision_id=True)
        x = self.proc(text=[text], images=im, do_resize=False, return_tensors="pt").to(self.device)
        h = self.model(**x, use_cache=False).last_hidden_state[0][x["input_ids"][0] == self.tok]
        assert len(h) == len(frames)
        p = torch.softmax(self.progress_head(h).float(), -1) @ torch.linspace(0, 1, 10, device=h.device)
        return p.tolist(), torch.sigmoid(self.success_head(h).float())[:, 0].tolist()
