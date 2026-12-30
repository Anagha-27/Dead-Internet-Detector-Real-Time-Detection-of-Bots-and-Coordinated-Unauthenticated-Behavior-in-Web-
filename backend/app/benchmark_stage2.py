import time
import torch
from app.models.schemas import ItemPayload
from app.services.stage2_binoculars import stage2_engine

def run_benchmark():
    print("--- STAGE 2 BENCHMARK RUN ---")
    
    # Mixed-length batch: short (10-20 token) + genuinely long (100-150+ token) comments.
    # Longest items here are 100-150+ GPT-2 tokens to exercise the real production ceiling.
    sample_texts = [
        # Short comments (~10-20 GPT-2 tokens each)
        "DM me on Telegram for crypto signals!",
        "Great post, totally agree with the analysis.",
        "Check my bio for free ETH airdrops now.",
        "Anybody else having issues with the app?",
        "This is a normal comment with genuine feedback.",
        "Crypto signals link in my profile bio!",
        "I started investing six months ago.",
        "Follow me for daily stock tips.",
        # Long realistic comments (~100-150+ GPT-2 tokens each)
        (
            "As an AI language model, it is important to note that the relationship between interest rates and market "
            "valuations is deeply complex and multifaceted. Furthermore, when central banks raise rates aggressively, "
            "the present value of future earnings decreases substantially, which puts significant downward pressure on "
            "equity multiples across all sectors. Moreover, fixed income assets become relatively more attractive to "
            "institutional investors, potentially driving meaningful capital rotation away from growth equities and "
            "toward shorter-duration instruments. In conclusion, investors should carefully consider duration risk, "
            "credit quality, and liquidity conditions across their entire portfolio when navigating a rising rate environment."
        ),
        (
            "I have been investing in diversified index funds and individual equities for approximately fifteen years now. "
            "My core strategy has consistently been to dollar-cost average at fixed intervals regardless of prevailing "
            "market conditions or macroeconomic headlines. I genuinely do not believe market timing is achievable for "
            "retail investors with any consistency. The academic and empirical data consistently demonstrates that missing "
            "just the ten best trading sessions in any given decade dramatically reduces compounded total returns relative "
            "to a passive buy-and-hold approach. My strong recommendation is to stay fully invested, minimize expense "
            "ratios through passive vehicles, rebalance annually to your target allocation, and avoid making emotional "
            "decisions based on short-term price movements or media narratives."
        ),
        (
            "The Federal Reserve's quantitative tightening program has been methodically reducing its balance sheet at "
            "a pace of approximately ninety-five billion dollars per month over the past year. This sustained withdrawal "
            "of reserves has had meaningful and measurable implications for liquidity conditions in both the overnight "
            "repo market and the broader investment-grade credit markets. Treasury yields across the curve have responded "
            "by climbing to multi-decade highs not seen since the early two-thousands, and the yield curve itself has "
            "remained deeply inverted for an extended period. Historically, an inverted yield curve of this duration "
            "and magnitude has been a highly reliable leading indicator of economic contraction within twelve to "
            "eighteen months, though the lag has varied considerably across cycles."
        ),
        (
            "I completely and fundamentally disagree with the central thesis of this article. The author is conflating "
            "correlation with causation in the most elementary and intellectually sloppy possible way. The mere fact "
            "that two economic variables move in the same direction over a short observational window does not provide "
            "any causal evidence that one drives the other. There are at minimum four major confounding variables that "
            "are entirely unaddressed and uncontrolled for in this analysis. Furthermore, the methodology section is "
            "thin to the point of being misleading, the sample size is wholly inadequate for the strength of the claims "
            "being asserted, and the conclusion section significantly overstates what the underlying data actually "
            "demonstrates. This would not pass peer review in any reputable economics journal."
        ),
        (
            "This entire development represents a genuine testament to the remarkable tapestry of human innovation and "
            "technological progress that continues to foster extraordinary growth across the entire global technology "
            "sector. The bright beacon of scientific advancement shines brilliantly on those forward-thinking individuals "
            "who are willing to delve deeply and thoughtfully into the vital role that artificial intelligence, machine "
            "learning, and distributed computing play in fundamentally reshaping our collective understanding of what is "
            "computationally possible. It is critically important to note that these transformative developments represent "
            "a fundamental and irreversible paradigm shift in how humanity approaches complex problem-solving at massive "
            "scale, and the downstream implications for productivity, economic growth, and social organisation are "
            "difficult to overstate in their scope and significance."
        ),
        (
            "Join my exclusive WhatsApp trading group now and start making guaranteed profits from the cryptocurrency "
            "markets today. Our team of professional traders and analysts has been consistently beating the market by "
            "enormous margins for the past five consecutive years using our proprietary algorithmic signal system. "
            "We offer real-time trade alerts, full portfolio transparency, weekly educational webinars with our senior "
            "analysts, and unlimited one-on-one coaching sessions. Our members have achieved average returns of over "
            "three hundred percent annually on their initial capital. DM me directly for the exclusive registration "
            "link and onboarding details. Membership is limited to the next fifty applicants only to maintain signal "
            "quality and group performance standards. Don't miss this genuinely life-changing opportunity."
        ),
        (
            "The ongoing convergence of large language model capabilities with multimodal perception systems is rapidly "
            "producing AI architectures that can simultaneously process and reason across text, images, audio, and "
            "structured data in ways that were considered firmly in the domain of science fiction as recently as five "
            "years ago. The implications for knowledge work, scientific research, software engineering, and creative "
            "industries are profound and are already beginning to manifest in measurable productivity gains across "
            "early adopter organisations. However, the governance frameworks, regulatory approaches, and societal "
            "adaptation mechanisms required to manage this transition responsibly remain significantly underdeveloped "
            "relative to the pace of technical capability advancement, which presents both near-term risks and "
            "longer-term structural challenges that policymakers and industry leaders are only beginning to grapple with."
        ),
    ]
    
    items = [
        ItemPayload(
            id=f"test_{i}",
            platform="reddit",
            username=f"user_{i}",
            text=text,
            post_url="https://reddit.com/r/test/comments/1",
            timestamp="2026-08-13T20:00:00Z"
        ) for i, text in enumerate(sample_texts)
    ]
    
    print(f"Benchmarking batch of {len(items)} items...")
    
    # Warmup / Lazy-load run
    start_warmup = time.perf_counter()
    _ = stage2_engine.evaluate_text(items[0].text)
    # Calculate token length spread
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained("gpt2")
    token_counts = [len(tok.encode(t.text)) for t in items]
    
    print(f"\nTEST BATCH CHARACTERISTICS:")
    print(f"Items: {len(items)}")
    print(f"Token counts range: {min(token_counts)} min to {max(token_counts)} max tokens")
    print(f"Average token length: {round(sum(token_counts)/len(token_counts), 1)} tokens/item")
    print(f"Token distribution: {sorted(token_counts)}")

    print(f"\nEXECUTING 3 CONSECUTIVE BATCHED EVALUATION RUNS:")
    run_times = []
    for run in range(1, 4):
        start_batch = time.perf_counter()
        _ = stage2_engine.evaluate_batch([item.text for item in items])
        elapsed = time.perf_counter() - start_batch
        run_times.append(elapsed)
        print(f" Run #{run}: {round(elapsed, 3)}s ({round((elapsed/len(items))*1000, 2)}ms/item)")

    avg_batch_time = sum(run_times) / len(run_times)
    avg_per_item = avg_batch_time / len(items)

    print(f"\nFINAL MULTI-RUN SUMMARY:")
    print(f"Average Batch Time across 3 runs: {round(avg_batch_time, 3)}s")
    print(f"Average Time per Item: {round(avg_per_item * 1000, 2)}ms")
    print(f"Target Budget (Step 15): 1.0s - 2.0s")
    print(f"Budget Met?: {'YES' if avg_batch_time <= 2.0 else 'NO'}")


if __name__ == "__main__":
    run_benchmark()
