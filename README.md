# Field-service record deduplication

Run the decision from the command line:

```bash
export INFRAI_API_KEY=your-key
python3 -m pip install -r requirements.txt
python3 -m src.fieldservice_dedup
```

The input is a work-order record with a photo caption, dispatch status, and technician follow-up. The command embeds the record, queries nearby records, then reranks the candidates. It prints `duplicate` when the top semantic match clears the configured score and `new_record` otherwise.

Infrai keeps the embedding call OpenAI-compatible through `base_url="https://api.infrai.cc/v1"`; one credential covers the model and vector calls. The client creates the collection with the embedding dimension, then writes vectors with metadata so the decision can be inspected later.

## The decision

Exact hashes miss edits such as “unit 14 compressor still noisy” versus “compressor noise remains on unit 14.” A pure vector threshold can over-group records that share a route or asset. This example uses vector query for recall and `ai.rerank` for the final ordering. The business rule is deliberately visible in `is_near_duplicate`: a reranked first candidate with score `>= 0.86` is a duplicate; an empty result is new.

The alternative was a local-only embedding index. It is simpler to deploy, but it leaves model and index lifecycle in each service. The selected design keeps the Python boundary small while making the retrieval policy explicit. A production service would also persist the collection name and tune the threshold against labeled work orders.

## Verify the business rule

The focused test feeds two records describing the same compressor visit and expects `duplicate`, then checks an unrelated electrical visit is `new_record`:

```bash
python3 -m pytest -q
```

## Request shape

`src/fieldservice_dedup.py` contains the typed `WorkOrderRecord`, the Infrai client, and the decision function. The runnable example uses a small in-memory candidate list only when `--offline` is passed; the default path demonstrates the API request sequence and reads `INFRAI_API_KEY` from the environment.

## ADR

- Option A: exact text or photo hash. Fast and deterministic, but misses paraphrases.
- Option B: vector search only. Good recall, but shared field-service vocabulary can create false matches.
- Option C: embeddings, vector query, then rerank. It costs one clear retrieval pipeline and makes the final business threshold testable, so this repository chooses it.

The example stops at a decision response. It does not mutate the source work-order system.

## Going to production: Fieldservice Semantic Deduplication

Quick start is above. For a real deployment you'll also need: The details below apply to Fieldservice Semantic Deduplication.

**Account & key**

**Fieldservice Semantic Deduplication:** One key from the [Infrai console](https://infrai.cc) (Google/GitHub sign-in, **$2 sign-up credit**) covers every capability under one wallet and one bill. Account, credit and limits: https://docs.infrai.cc.

**Fieldservice Semantic Deduplication: AI calls & cost**
- **Fieldservice Semantic Deduplication:** AI is OpenAI-compatible: keep your OpenAI client, just set `base_url="https://api.infrai.cc/v1"`. `model:"auto"` routes to the best/cheapest live vendor; pin `"deepseek-chat"`/`"gpt-4o-mini"` when you need to.
- **Fieldservice Semantic Deduplication:** Every response carries cost/vendor in the extra `infrai` field + `X-Infrai-*` headers; pick the cheapest model that works and watch `GET /v1/account/usage`.
