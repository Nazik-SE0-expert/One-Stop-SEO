# Getting Cited or Mentioned by LLM Answer Engines (GEO), 2024-2026 Evidence

Research date: 2026-12-10. Evidence labels used below: **[Peer-reviewed]**, **[Preprint]** (arXiv, not checked for peer review), **[Vendor doc]** (official crawler docs), **[Industry study]** (vendor research with stated method; the vendors sell SEO/GEO tools, so they have an interest in the results), **[Secondary]** (press coverage or summaries).

## 1. What the GEO paper (Aggarwal et al., KDD 2024) found, and the follow-up work

### Takeaway
In a controlled setting where the source was already in the engine's context, adding quotations, statistics and citations to that source raised its "visibility" by about 30-40%, and keyword stuffing lowered it. Lower-ranked sources gained the most. A 2026 survey of 45 studies says these gains depend on the source already being retrieved. It finds no technique with a stable, cross-platform effect on getting discovered in the first place.

### Cited Findings
- **[Peer-reviewed]** The paper is Aggarwal, Murahari, Rajpurohit, Kalyan, Narasimhan and Deshpande, "GEO: Generative Engine Optimization", accepted to KDD 2024 (v1 Nov 16 2023; v3 Jun 28 2024). The abstract's headline is that GEO can boost visibility "by up to 40%" and that effectiveness varies by domain. — [arXiv 2311.09735](https://arxiv.org/abs/2311.09735)
- Setup: GEO-bench has 10,000 queries (8K train / 1K validation / 1K test) drawn from 9 source datasets, with 7 categories and 25 domains. The test engine was GPT-3.5-turbo given the top 5 Google results, at temperature 0.7. The two metrics are Position-Adjusted Word Count (PAWC) and Subjective Impression (SI, 7 sub-metrics). — [arXiv HTML v3](https://arxiv.org/html/2311.09735v3)
- Table 1 (GEO-bench; baseline PAWC 19.5, SI 19.3). Percentages are computed from the table values: — [arXiv HTML v3](https://arxiv.org/html/2311.09735v3)
  - Quotation Addition: PAWC 27.8 (+42.6%), SI 24.7 (+28.0%). Best single method.
  - Statistics Addition: PAWC 25.9 (+32.8%), SI 23.7 (+22.8%).
  - Fluency Optimization: PAWC 25.1 (+28.7%), SI 21.9 (+13.5%).
  - Cite Sources: PAWC 24.9 (+27.7%), SI 21.9 (+13.5%).
  - Technical Terms: +18.5% PAWC. Authoritative tone: +11.8% PAWC, +18.7% SI. Easy-to-Understand: +13.8% PAWC. Unique Words: +6.2% PAWC.
  - Keyword Stuffing: PAWC 17.8 (-8.7%). The paper considers it ineffective for generative engines.
  - The paper's text reports the best gains as 41% (PAWC) and 28% (SI), slightly different from the table-derived numbers.
- Lower-ranked sources benefit most (Table 2): — [arXiv HTML v3](https://arxiv.org/html/2311.09735v3)
  - Cite Sources: rank-5 sources +115.1%, rank-1 sources -30.3%.
  - Quotation Addition: rank-5 +99.7%, rank-1 -22.9%.
  - Statistics Addition: rank-5 +97.9%, rank-1 -20.6%.
- Combinations: Fluency + Statistics was the best pair, more than 5.5% better than any single method. Cite Sources averaged a 31.4% gain when combined with other methods. This analysis used only a 200-example subset. — [arXiv HTML v3](https://arxiv.org/html/2311.09735v3)
- Real engine test on Perplexity.ai (Table 7, baseline PAWC 24.0): — [arXiv HTML v3](https://arxiv.org/html/2311.09735v3)
  - Quotation Addition: PAWC +22%, SI +30%.
  - Statistics Addition: PAWC +9%, SI +37%.
  - Cite Sources: PAWC about +12% (the paper's text says "up to 9%", which does not match the table).
  - Keyword Stuffing: about -9%.
- Domain dependence (Table 3): — [arXiv HTML v3](https://arxiv.org/html/2311.09735v3)
  - Authoritative tone works best in Debate, History and Science.
  - Statistics works best in Law/Government, Debate and Opinion.
  - Quotations work best in People & Society, Explanation and History.
  - Cite Sources works best in Statement, Facts and Law/Government.
  - Fluency works best in Business, Science and Health.
- **[Preprint]** Critical survey by Martinez, "Optimizing Visibility in Generative Engines: A Critical Survey of GEO (2023-2026)": — [arXiv 2607.14035](https://arxiv.org/abs/2607.14035)
  - It reviews 45 studies from Nov 2023 to Jul 2026.
  - It models GEO as a stochastic, partially observable pipeline: search activation, crawl/index, retrieval, reranking, context allocation, citation, prominence, absorption, fidelity and user behavior.
  - Topical relevance and context position are the most reproducible levers. Generic heuristics transfer poorly.
  - Competition can erode individual gains, and rewrites aimed at being cited can hurt retrieval.
  - Commercial audits show low source overlap and large run-to-run variability.
  - The original GEO gains are "conditional on a source already being present in a fixed context." No reviewed technique shows a stable, longitudinal, cross-platform effect on organic discoverability.
- **[Preprint]** Chen, Wang, Chen and Koudas (Toronto), "Generative Engine Optimization: How to Dominate AI Search", Sep 10 2025: — [arXiv 2509.08919](https://arxiv.org/abs/2509.08919)
  - Large controlled experiments across verticals, languages and paraphrases.
  - AI search shows a "systematic and overwhelming bias towards Earned media" (third-party coverage), while Google shows a more balanced mix.
  - Engines differ in domain diversity, freshness, cross-language stability and sensitivity to phrasing.
  - The authors recommend machine-scannable content, earning third-party coverage, engine- and language-specific tactics, and countering "big brand bias".
  - I could not extract exact shares from the PDF.
- **[Preprint]** Zhang, He and Yao, "From Citation Selection to Citation Absorption" (v2 Apr 30 2026): — [arXiv 2604.25707](https://arxiv.org/abs/2604.25707)
  - Sample: 602 controlled prompts across ChatGPT, Google AI Overview/Gemini and Perplexity, giving 21,143 citations, 23,745 citation-level feature records, 18,151 fetched pages and 72 features.
  - Perplexity and Google cite more sources. ChatGPT cites fewer, but each cited page has more influence on the answer.
  - High-influence pages tend to be longer, more structured, semantically aligned with the query, and rich in extractable evidence: definitions, numerical facts, comparisons and procedural steps.
- **[Preprint]** Jiang et al., "Understanding ChatGPT Citations: Evidence from Production Web Search Across Model Generations" (Oct 2026): — [arXiv 2610.15382](https://arxiv.org/abs/2610.15382)
  - Covers ChatGPT 5.2-5.5 in Instant and Thinking modes. GPT-5.4 Thinking often runs multiple retrieval rounds.
  - Google Search plus the OpenAI Responses API, used together as external proxies, "recover only about one quarter of cited URLs."
  - A supervised model built on those signals reaches AUC above 0.74 (GPT-5.3 and 5.5).
- Other 2025-2026 preprints I found but did not read in detail:
  - GEO-16 framework for B2B SaaS citations: [arXiv 2509.10762](https://arxiv.org/pdf/2509.10762v1)
  - Diagnosing and repairing citation failures: [arXiv 2603.09296](https://arxiv.org/pdf/2603.09296)
  - Competitive GEO, i.e. which of two retrieved candidates gets cited first: [arXiv 2605.25517](https://arxiv.org/html/2605.25517)

### Inferences
- On-page checks a tool can automate, all grounded in GEO and the absorption research:
  - Presence and density of numeric statistics, each with a source.
  - Quotations attributed to named experts or organizations.
  - Outbound citations to authoritative sources.
  - Fluency and readability.
  - Definitions, comparisons and step lists.
  - Structured headings.
  - A penalty for keyword stuffing.
- These checks should be framed as "increases the chance of being used once retrieved", not "gets you retrieved". Retrieval depends on indexing, search ranking and off-site signals.
- Effects differ by domain, so a tool could weight checks by content category. For example, weight statistics more for legal or government content and quotations more for people or history content.

### Gaps
- I found no independent, peer-reviewed replication of the exact 30-40% numbers on live 2025-2026 engines. The 2026 survey implies gains are conditional and weaker in competitive, real-world settings.
- Exact earned/owned/social percentages from Chen et al. 2025 were not extractable (the PDF was too large to fetch).

## 2. How each engine retrieves sources, and which crawler controls matter

### Takeaway
Each vendor separates its training crawler from its search/retrieval crawler, and from user-triggered fetchers. To be citable you must allow the search bots: OAI-SearchBot, Claude-SearchBot, PerplexityBot, and Googlebot for Google. Blocking training bots (GPTBot, ClaudeBot, Google-Extended) does not, according to the vendors, remove you from search answers.

### Cited Findings
- **[Vendor doc] OpenAI:** — [OpenAI bots documentation](https://developers.openai.com/api/docs/bots)
  - **OAI-SearchBot** surfaces sites in ChatGPT search. "Sites that are opted out of OAI-SearchBot will not be shown in ChatGPT search answers" (they can still appear as navigational links). Changes take about 24 hours.
  - **GPTBot** crawls for foundation-model training.
  - **ChatGPT-User** makes user-initiated fetches. robots.txt "may not apply", and it does not determine search inclusion.
  - The settings are independent: blocking GPTBot does not remove a site from ChatGPT search. If both bots are allowed, OpenAI may use one crawl for both.
- **[Preprint]** ChatGPT's cited URLs are hard to predict from outside. Google results plus the OpenAI Responses API recover only about 25% of them. — [arXiv 2610.15382](https://arxiv.org/abs/2610.15382)
- **[Secondary]** Semrush links ChatGPT's mid-Sep 2025 drop in Reddit/Wikipedia citations to Google removing the num=100 parameter around Sep 11 2025. Semrush's own analyst doubts this is the sole cause. This is circumstantial evidence that ChatGPT relied partly on Google SERP data. — [Semrush](https://www.semrush.com/blog/most-cited-domains-ai/)
- **Anthropic** (official page not fetched; these come via SEJ, Feb 25 2026): — [Search Engine Journal](https://www.searchenginejournal.com/anthropics-claude-bots-make-robots-txt-decisions-more-granular/568253/)
  - The three bots each have their own robots.txt token: **ClaudeBot** (training), **Claude-SearchBot** (indexing for search) and **Claude-User** (user-requested fetches).
  - Anthropic says all three honor robots.txt, including Claude-User.
  - Blocking Claude-SearchBot "prevents our system from indexing your content for search optimization, which may reduce your site's visibility".
- **[Vendor doc] Perplexity:** — [Perplexity bots documentation](https://docs.perplexity.ai/guides/bots)
  - **PerplexityBot** surfaces and links sites in Perplexity search and is not used for foundation-model training. It respects robots.txt.
  - **Perplexity-User** makes user-requested fetches and "generally ignores" robots.txt.
- **[Vendor doc] Google:** — [Google common crawlers](https://developers.google.com/search/docs/crawling-indexing/google-common-crawlers)
  - Google-Extended "doesn't have a separate HTTP request user agent string". It is a robots.txt control token, and crawling uses existing Google user agents.
  - The page I fetched did not state its effect on Search, AI Overviews or Gemini grounding.
  - Google plans to support a shared training-preference token, `user-agent: __usage_ai-training`, in early 2027.

### Inferences
- A tool's robots.txt checker should flag, as critical, any block on OAI-SearchBot, Claude-SearchBot, PerplexityBot or Googlebot/Bingbot.
- It should treat blocks on GPTBot, ClaudeBot or Google-Extended as a training opt-out choice, not a visibility error.
- It should note that the user-triggered agents (ChatGPT-User, Perplexity-User) may bypass robots.txt.
- Classic indexability still matters, because these engines run on search indexes: being indexed and ranking in Google/Bing is a precondition.

### Gaps
- Not verified from primary sources in this session:
  - Which search backend Claude's web search uses (reported elsewhere as Brave, unconfirmed here).
  - How Gemini grounding with Google Search selects sources.
  - Grok's use of X posts and web search.
  - Microsoft Copilot's use of the Bing index.
- Whether Google-Extended affects Gemini grounding was not confirmed from Google's page.

## 3. Which domains and pages LLMs cite: brand mentions, Reddit, Wikipedia, YouTube, freshness, listicles

### Takeaway
Off-site signals dominate. Branded web mentions and YouTube mentions correlate far more with AI visibility than backlinks do. Reddit, Wikipedia, LinkedIn and YouTube are among the most-cited domains, but their shares swing sharply month to month. Cited pages are somewhat fresher than Google's top results. "Best X" listicles were heavily cited in 2025, but ChatGPT cut listicle citations in early 2026 and kept the fresher, more comprehensive, better-sourced lists.

### Cited Findings
- **[Industry study] Ahrefs, 75K brands, AI Overviews (2025):** — [Ahrefs](https://ahrefs.com/blog/ai-overview-brand-correlation/)
  - Branded web mentions had a Spearman correlation of 0.664 with AI Overview visibility, versus 0.218 for backlinks.
  - Top-quartile brands by mentions averaged 169 AIO mentions, versus 14 for the next quartile.
  - 26% of brands had zero AIO mentions.
  - Ahrefs states that correlation is not causation.
- **[Industry study] Ahrefs update, Dec 2025 (ChatGPT, AI Mode, AIO):** — [Ahrefs](https://ahrefs.com/blog/ai-brand-visibility-correlations)
  - YouTube mentions had the strongest correlation, about 0.737.
  - Branded web mentions: 0.709 (AI Mode), 0.664 (ChatGPT), 0.656 (AIO).
  - The three assistants largely mention the same brands (overlap correlation 0.779).
  - The search tool's summary supplied these numbers; I did not fetch the page.
- **[Industry study] Profound, about 30M citations, Aug 2024 to Jun 2025:** — [SE Roundtable](https://www.seroundtable.com/chatgpt-google-aio-sources-39578.html); [Profound](https://www.tryprofound.com/blog/ai-platform-citation-patterns)
  - Wikipedia was 47.9% of ChatGPT's top-10 cited sources.
  - Reddit was 21% for AIO and 46.7% for Perplexity, also within top-10 sources.
  - As a share of all citations, these fall to about 7.8% (Wikipedia on ChatGPT) and 6.6% (Reddit on Perplexity).
- **[Industry study] Semrush, 230K+ prompts, 100M+ citations, weekly Jul 14 to Oct 12 2025:** — [Semrush](https://www.semrush.com/blog/most-cited-domains-ai/)
  - Top domains: ChatGPT led by Reddit and Wikipedia, then Medium, Forbes and LinkedIn. AI Mode: LinkedIn, YouTube, Reddit and Google properties. Perplexity: Reddit, LinkedIn, NIH, Microsoft and Google.
  - Reddit's presence in ChatGPT responses fell from about 60% to about 10% around mid-Sep 2025. Wikipedia's fell from about 55% to under 20%.
- **[Secondary]** Reddit, citing Profound data, claimed the top-cited domain spot across AI models. — [Press Gazette](https://pressgazette.co.uk/news/reddit-claims-top-spot-as-most-cited-domain-in-ai-generated-answers/)
- **[Industry study] Ahrefs, about 17M citations across ChatGPT, Perplexity, Gemini, Copilot and AIO, Jul 28 2025:** — [Ahrefs](https://ahrefs.com/blog/do-ai-assistants-prefer-to-cite-fresh-content)
  - AI-cited content is on average 25.7% fresher than Google's organic top results. ChatGPT shows the strongest preference and AIO almost none.
  - Average cited content is still nearly 3 years old.
  - The search tool's summary supplied these numbers; I did not fetch the page.
- **[Industry study] Ahrefs "best" lists, 750 ChatGPT prompts plus 26,283 source URLs, Dec 4 2025:** — [Ahrefs](https://ahrefs.com/blog/best-lists-research/)
  - "Best X" blog lists were 43.8% of cited page types.
  - 79.1% of 1,100 dated lists had been updated in 2025.
  - 35% of cited best lists were on low-authority domains.
  - A publisher's own self-promotional list appeared in 34% of the software prompts where that publisher was recommended.
  - A separate Ahrefs analysis found 28% of ChatGPT's most-cited pages had zero organic visibility.
- **[Industry study] Seer Interactive, about 2M citations, Nov 2025 to Feb 2026, ChatGPT vs AIO, published Feb 25 2026:** — [Seer Interactive](https://www.seerinteractive.com/insights/the-listicle-window-is-closing-in-ai-search-30-decline-mom)
  - ChatGPT listicle citations fell 30% from December to January (160K to 111K). The listicle citation rate went from 17.8% to 15.5%.
  - Citations per response fell from 11.96 to 9.18.
  - Wikipedia's share rose from 3.6% to 5.9%. Reddit's nearly tripled. G2, Capterra, LinkedIn and Yelp gained.
  - The 78 listicles that grew against the trend were dated "2026", covered 10-20 options rather than 5-8, cited external data or disclosed their methodology, and used numbered lists with pros/cons, pricing and "best for" sections.
- **[Industry study, lower confidence]** Wix Studio (75K AI answers) found listicles the top format across ChatGPT, AI Mode and Perplexity. HubSpot's State of AEO 2026 says comparison content performs best on ChatGPT. — [Wix](https://www.wix.com/studio/ai-search-lab/research/content-types-most-cited-by-llms); [HubSpot](https://blog.hubspot.com/marketing/content-format-types-that-earn-citations)
- **[Preprint]** Chen et al.: AI search has an "overwhelming bias towards Earned media". — [arXiv 2509.08919](https://arxiv.org/abs/2509.08919)

### Inferences
- Measurable signals a tool can check:
  - Content-level: a visible "last updated" date; a current year in the title of time-sensitive pages; number of options compared (10-20 for listicles); attributed data and methodology sections; comparison tables; pros/cons and "best for" blocks.
  - Off-site: the brand's mention footprint across the web, YouTube, Reddit, Wikipedia, LinkedIn, and review sites such as G2 and Capterra.
- The evidence is correlational, and platform policy changes can wipe out any single tactic within weeks (the Sep 2025 Reddit drop and the early-2026 listicle purge). A tool should present these signals as tendencies, not guarantees.

### Gaps
- Not fetched or verified:
  - BrightEdge and Similarweb 2025 studies.
  - Kevin Indig's Growth Memo analyses.
  - Primary pages for Peec AI (30M sources) and Evertune (25K URLs).
- Structured-data and schema effects on citation: no strong study found in this session.

## 4. llms.txt: what it is, adoption, and whether engines use it

### Takeaway
llms.txt is a proposed markdown file at /llms.txt that summarizes a site for LLMs. Log evidence shows almost no AI retrieval bots request it, and a large correlation study found no link to citation frequency. No major engine has been shown to use it for answers.

### Cited Findings
- **[Industry study] Ahrefs, 137K domains (May 2026):** — [Ahrefs](https://ahrefs.com/blog/llmstxt-study/); [Search Engine Journal](https://www.searchenginejournal.com/97-of-llms-txt-files-got-no-requests-ahrefs-data-shows/579478/)
  - 97% of llms.txt files received zero requests.
  - GEO/AEO tools and other non-AI clients sent more requests than any single AI bot. AI retrieval bots made only 1.1% of llms.txt requests, and the top named AI requesters were Claude-Code and GPTBot.
  - Ahrefs gives 28% adoption among its customers as an upper bound, since its user base is skewed toward SEO-aware sites.
- **[Industry study, cited secondhand]** SE Ranking's analysis of 300K domains found no connection between having llms.txt and AI citation frequency. — via [Ahrefs](https://ahrefs.com/blog/llmstxt-study/) / search summary
- Common Crawl published a content analysis of llms.txt files from its July 2026 crawl. It covers what the files contain, not whether bots use them. — [Common Crawl](https://commoncrawl.org/blog/a-content-analysis-of-llms-txt-files-from-the-july-2026-crawl-archive)

### Inferences
- A tool can offer llms.txt generation as a low-cost optional extra, labeled "no evidence it improves citations". It should never score it as a ranking factor.

### Gaps
- I found no official statement from OpenAI, Anthropic, Google or Perplexity in this session confirming that they consume llms.txt for search answers.

## 5. How to measure LLM visibility honestly, and what cannot be guaranteed

### Takeaway
Answers are highly non-deterministic: the same prompt rarely returns the same brand list or order twice. Honest measurement means sampling each prompt many times across paraphrases and engines, and reporting how often a brand is included (with confidence intervals) rather than its "rank". API responses only approximate what consumers see in the apps. Citation does not guarantee influence on the answer or any traffic.

### Cited Findings
- **[Industry study] SparkToro + Gumshoe, Jan 2026:** — [MediaPost](https://www.mediapost.com/publications/article/412364/ai-brand-recommendations-chaotic-inconsistent.html); [Etavrian summary](https://www.etavrian.com/news/ai-brand-recommendation-instability-study)
  - 600 volunteers ran 12 prompts about 2,961 times through ChatGPT, Claude and Google AI.
  - Over 60-100 repeats, ChatGPT and Google AI returned the same brand list less than 1% of the time, and the same order less than 0.1% of the time.
  - Which brands get included was fairly stable: top headphone brands appeared in 55-77% of 994 responses.
- **[Preprint]** The 2026 survey reports that commercial audits show "low source overlap" and "substantial run-to-run variability". It recommends repeated measurements, paraphrases, controls, human validation and multi-actor interference testing. — [arXiv 2607.14035](https://arxiv.org/abs/2607.14035)
- **[Preprint]** External proxies (Google Search plus the OpenAI Responses API) recover only about 25% of URLs cited in production ChatGPT. API-based monitoring therefore under-represents what the consumer product cites. — [arXiv 2610.15382](https://arxiv.org/abs/2610.15382)
- **[Preprint]** Being cited is not the same as being used. Citation selection and absorption diverge, so a tool should measure both: whether the URL is cited, and whether its facts or phrasing appear in the answer. — [arXiv 2604.25707](https://arxiv.org/abs/2604.25707)
- **[Industry study]** Platform-level swings make single snapshots unreliable. Examples: Reddit in ChatGPT responses fell from about 60% to about 10% in weeks ([Semrush](https://www.semrush.com/blog/most-cited-domains-ai/)), and ChatGPT listicle citations fell 30% month over month ([Seer](https://www.seerinteractive.com/insights/the-listicle-window-is-closing-in-ai-search-30-decline-mom)).

### Inferences
- Recommended protocol for an automated tool:
  1. Build a fixed prompt set of about 20-50 prompts per topic, each with 3-5 paraphrases.
  2. Query each engine's API with web search enabled, N≥10-20 samples per prompt.
  3. Record three things per sample: whether the brand is mentioned, whether the domain or URL is cited, and the cited URLs.
  4. Compute inclusion rate with a 95% confidence interval (Wilson interval), and share of voice versus named competitors.
  5. Track results weekly and annotate known platform changes.
  6. Label results as "API sample, may differ from consumer app, location and personalization".
- What cannot be guaranteed or honestly claimed:
  - Any specific citation, position or rank.
  - That on-page edits cause retrieval.
  - That results persist after model or index updates.
  - That a citation leads to clicks.
  - That API outputs match what logged-in users see.

### Gaps
- No vendor publishes how often API web-search results match consumer-app results, beyond the ~25% proxy-recovery finding.
- I found no peer-reviewed standard for the sample size N. The values above are a reasoned recommendation, not sourced.
