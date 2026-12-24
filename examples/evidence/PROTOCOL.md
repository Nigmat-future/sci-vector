# How to read the evidence pairs

This is a small, constructed challenge for the arrow checker. It does not estimate how often errors occur in published figures. The figure labels and deliberately wrong arrows are editorial examples. They are not statements attributed to the authors.

## Sampling

Four articles supplied 40 development pairs. The rules were tuned on these articles and on synthetic sentences. Then the evidence modules were frozen for a separate check on three demonstration articles. The three articles were selected by topic and licence. Only titles and metadata were checked before the freeze in this run. An earlier proposed five-article evaluation was not performed.

For each additional article choose eight sentences with two nameable endpoints, from the title, abstract or main text. Prefer statements about the study itself. Keep enough context to preserve conditions, negation and uncertainty. Choose examples by hand before running the checker. Use one quotation per pair. Create one error by reversing the endpoints, changing the sign, dropping an inhibitory label, qualifier, perturbation or negation, or changing an association into a cause.

The same implementation effort produced the rules and examples. Selection and interpretation involve judgement. The separate check is neither random nor independently annotated.

## Scoring

Count a wrong version as caught if at least one high-risk flag occurs on the relation or either endpoint. Count a correct version with any such flag as a false alarm. A pair can count towards both. A review question alone counts towards neither. Report all misses and false alarms. The earlier checker sees the cited passage. The current checker also receives the exact quotation. Run both on the same additional pairs once.

The frozen rules are in `sci-vector/scripts/narratives`. SHA-256 prefixes for this run are `19DB63BE2271` (arrows), `1232C858A2D5` (claims), `F9E08DA4ED0F` (language), `D3ABBD412162` (names) and `59E55FE50E63` (review). After scoring, formatting alone changed the last two affected files to `392C3B285BB8` (language) and `68D7188F2C1D` (review). Their Python syntax trees were checked for equality.
