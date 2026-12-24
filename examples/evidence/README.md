# Checking an arrow against a sentence

Each row pairs a reading of a published passage with a deliberately altered arrow. The alterations are ours. They are not errors found in the papers. Read the [sampling and scoring notes](PROTOCOL.md) before comparing the results.

| Articles | Checker | Wrong arrows flagged | Misses | Correct arrows flagged |
| --- | --- | ---: | ---: | ---: |
| Four development articles, 40 pairs | [Earlier](tuning-baseline.json) | 21 | 19 | 3 |
| [Development pairs](tuning.json) | [First check](tuning-results.json) | 39 | 1 | 0 |
| Same 40 pairs | [Current](tuning-current.json) | 40 | 0 | 0 |
| Three additional articles, 24 pairs | [Earlier](additional-baseline.json) | 16 | 8 | 8 |
| [Additional pairs](additional.json) | [First check](additional-results.json) | 22 | 2 | 3 |
| Same 24 pairs | [Current](additional-current.json) | 23 | 1 | 0 |

The earlier checker uses the review rules from `ff58632` and reads the whole passage. It was run with a compatible spec that accepts the quotation field. Each linked result includes every pair and flag. The first check missed `hmgb1-5` in development. On the additional set it missed `phl-3` and `d2h-6`, and raised false alarms on `spd-6`, `phl-8` and `d2h-1`. A flag on both versions counts in both columns.

The current results are regression checks. Both sets were available during development, including the case about omitting a dysfunction. The one remaining miss, `d2h-6`, drops “can” from a claim. The checker raises a review question below the high-risk threshold. One correct development arrow also received a review question. These counts are specific to this constructed sample. See the [separate test of extraction from unfamiliar articles](../../docs/validation/readers.md).

Run locally from the repository root.

```sh
python examples/evidence/score.py examples/evidence/tuning.json
python examples/evidence/score.py examples/evidence/additional.json --verbose
```

## Article credits

All seven papers are licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The links below identify the original articles and full author lists. The text files contain selected passages from Europe PMC full-text XML. Paragraphs were selected, XML markup was removed and whitespace was normalized. Some figure references and labels run together. The labels, example plans and drawings are schematic interpretations.

| Excerpt | Source |
| --- | --- |
| [PMC10660914](articles/PMC10660914.txt) | Yi Xu et al. (2023). [Clathrin light chain A facilitates small extracellular vesicle uptake to promote hepatocellular carcinoma progression](https://doi.org/10.1007/s12072-023-10562-5). *Hepatology International*. |
| [PMC9740799](articles/PMC9740799.txt) | Trung-Loc Ho et al. (2022). [HMGB1 Promotes In Vitro and In Vivo Skeletal Muscle Atrophy through an IL-18-Dependent Mechanism](https://doi.org/10.3390/cells11233936). *Cells*. |
| [PMC8748677](articles/PMC8748677.txt) | Bo Young Nam et al. (2022). [PGC-1α inhibits the NLRP3 inflammasome via preserving mitochondrial viability to protect kidney fibrosis](https://doi.org/10.1038/s41419-021-04480-3). *Cell Death & Disease*. |
| [PMC8924544](articles/PMC8924544.txt) | Manuela Jurca et al. (2022). [ZEITLUPE Promotes ABA-Induced Stomatal Closure in Arabidopsis and Populus](https://doi.org/10.3389/fpls.2022.829121). *Frontiers in Plant Science*. |
| [PMC10307812](articles/PMC10307812.txt) | Seishi Aihara et al. (2023). [Spermidine from arginine metabolism activates Nrf2 and inhibits kidney fibrosis](https://doi.org/10.1038/s42003-023-05057-w). *Communications Biology*. |
| [PMC10746122](articles/PMC10746122.txt) | Yueheng Qi et al. (2023). [Phloretin Inhibits Quorum Sensing and Biofilm Formation in Serratia marcescens](https://doi.org/10.3390/molecules28248067). *Molecules*. |
| [PMC11967838](articles/PMC11967838.txt) | Zhijuan Zhang et al. (online 2024). [D2HGDH Deficiency Regulates Seizures through GSH/Prdx6/ROS‐Mediated Excitatory Synaptic Activity](https://doi.org/10.1002/advs.202404488). *Advanced Science*. |
