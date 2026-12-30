import sys, os, math
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(project_root, "backend"))
sys.path.insert(0, project_root)
from app.services.stage2_binoculars import stage2_engine
from scripts.test_layer2_content import TEST_TEXTS

stage2_engine._lazy_load()
texts = [t["text"] for t in TEST_TEXTS]
ppls_obs = stage2_engine.compute_perplexity_batch(texts, stage2_engine.observer_model, stage2_engine.observer_tokenizer)
ppls_perf = stage2_engine.compute_perplexity_batch(texts, stage2_engine.performer_model, stage2_engine.performer_tokenizer)

print(f"{'Type':<18} {'ObsLoss':<10} {'PerfLoss':<10} {'Ratio':<8} {'Text':<35}")
print("-" * 85)
for t_info, o, p in zip(TEST_TEXTS, ppls_obs, ppls_perf):
    l_o = math.log(max(1e-6, o))
    l_p = math.log(max(1e-6, p))
    ratio = l_p / (l_o + 1e-6)
    print(f"{t_info['type']:<18} {l_o:<10.3f} {l_p:<10.3f} {ratio:<8.3f} {t_info['text'][:35]}...")
