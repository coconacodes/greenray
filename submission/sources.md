# Sources

## External facts quoted in the abstract

Links were not opened during the build (no internet in the build container). Check each before submitting.

- **Directive (EU) 2024/825**: Official Journal of the European Union, L series; EUR-Lex: https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=OJ:L_202400825
- **27 September 2026**: Directive (EU) 2024/825, Article 4: member states apply the measures from 27 September 2026
- **53.3%**: European Commission press release IP/23/1692: 53.3% of environmental claims examined were vague, misleading or unfounded; https://ec.europa.eu/commission/presscorner/detail/en/ip_23_1692
- **€30.3 billion**: European Commission, DG Trade, EU-Malaysia trade relations page: EU imports of goods from Malaysia, 2025; https://policy.trade.ec.europa.eu/eu-trade-relationships-country-and-region/countries-and-regions/malaysia_en
- **10 December 2026**: rulebook/quotes.json: excerpts checked by the team against the EUR-Lex Official Journal PDF on 10 December 2026

## Other sources

- European Commission Q&A on Directive (EU) 2024/825 (empowering consumers for the green transition)
- Freshfields, "EmpCo goes live" (May 2026): infringement proceedings over transposition
- Bird & Bird on the adoption of the Directive: examples of generic environmental claims
- RapidOCR (https://github.com/RapidAI/RapidOCR): Apache-2.0 licence for the code and the converted models
- wordfreq 3.1.1 by Robyn Speer (https://github.com/rspeer/wordfreq): the English and Malay word list in rulebook/words.txt, CC BY-SA 4.0
- climatebert/environmental_claims dataset card: labels are claim / not claim, which is why GreenRay has no vagueness score
- Prior art: EcoClaim, Veridex, greenwashing-detection-app, greenwashing-check (see prior_art.md)

## Numbers measured by GreenRay

Every measured number in this package is copied from docs/RESULTS.md, which only the tools write:

- Rules (31), version and test counts: section 'tests' (tools/run_tests.py)
- Mock-pack self-check (13 of 13 claims, 11 packs): section 'mock' (tools/eval_real.py --dir mocks)
- Speed (0.27 s photo, 0.81 s camera): section 'speed' (tools/bench.py)
- Real packs: none measured yet
