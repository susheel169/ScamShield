# Local models and held-out evaluation

The release includes two trained linear classifiers, their JSON coefficients, trusted SHA-256 pins and a machine-readable evaluation at `backend/ml/artifacts/evaluation.json`. The app runs inference in Python without scikit-learn, a GPU or a commercial API. It never fits a model during startup or scanning.

## Data provenance

Both archives were acquired on 5 December 2026. The ZIP includes derived numeric artifacts and attribution. The source corpora can contain personal content or active malicious addresses and are acquired only by the optional training command.

| Dataset and attribution | Label and source | Raw → usable | Cleaning and source limitations |
| --- | --- | --- | --- |
| SMS Spam Collection, Tiago A. Almeida and José María Gómez Hidalgo | UCI 228, ordinary SMS (ham) and spam. CC BY 4.0. [Dataset and license](https://archive.ics.uci.edu/dataset/228/sms+spam+collection) | 5,574 → 5,159 | Removed 415 repeated normalized records. No conflicting keys. Historical English SMS includes Singapore student messages and UK-reported spam. It gives no ground truth for fraud, modern WhatsApp, Indian recruitment or regional-language accuracy. |
| PhiUSIIL Phishing URL Dataset, Arvind Prasad and Shalini Chandra | UCI 967. Original labels 1 legitimate, 0 phishing. Training remaps phishing to positive. CC BY 4.0. [Dataset and license](https://archive.ics.uci.edu/dataset/967/phiusil+phishing+url+dataset) · [Authors’ dataset](https://data.mendeley.com/datasets/shwpxscxy2/2) | 235,795 → 234,678 | Discarded 9 unusable URLs, 1,107 duplicate occurrences and one conflicting unique key. Only raw address and label were used. URL shape and collection-source differences can inflate performance. |

The training changes comprise normalization, grouping, numerical feature extraction, model fitting and aggregation into metrics. The two fitted artifact files may be reused with this attribution under [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/). The dataset authors and UCI do not endorse these results. Job, payment, email, multilingual rules, OCR and QR have functional tests. They have no independently measured fraud-classification accuracy in this release.

| Archive | SHA-256 |
| --- | --- |
| UCI SMS archive | `1587ea43e58e82b14ff1f5425c88e17f8496bfcdb67a583dbff9eefaf9963ce3` |
| UCI PhiUSIIL archive | `0a639fd03aea6308c5b1c10c92aa23c2ce1505447a9137271865cd0badc9a59a` |

## Training and leakage controls

Normalized SMS uses Unicode NFKC, case folding and whitespace normalization. Features then replace URLs, email addresses and digits with template tokens and use up to 900 characters. Word unigrams/bigrams and character 3/4-grams map deterministically to 8,192 BLAKE2s buckets with sublinear TF, fitted IDF and L2 normalization. Exact templates share a group. For texts with at least five word bigrams, connected clusters with bigram Jaccard similarity of at least 0.8 also share a group.

URL normalization removes fragments, standardizes scheme/host and default ports, and preserves case of paths and values. Every canonical address receives one label or is discarded if conflicting. The group is the registrable domain using the bundled public suffix list including private suffixes, falling back to the host. Seventeen lexical input features include lengths, subdomain depth, query/path structure, hostname character distribution, encoding, IP literals, credential components and action terms. Training has no access to HTML, page content or precomputed dataset features. Feature definitions are in `app/detection/features.py`.

A SHA-256 partition of group and seed `4103` assigns groups to 70/15/15 train, validation and held-out test targets. Scalers and IDF fit on training data for candidate comparison. The candidate with higher validation macro-F1 is refit on train plus validation. The test partition is used once for evaluation. The train, validation and test group sets have zero intersection under the stated grouping rules. Similar messages in different wording or campaigns across unrelated domains can still share patterns.

| Task | Train / validation / test records | Groups in those splits | Logistic validation macro-F1 | Linear SVM validation macro-F1 | Selected |
| --- | --- | --- | ---: | ---: | --- |
| SMS | 3,641 / 741 / 777 | 3,535 / 713 / 758 | 0.95920 | 0.96808 | Linear SVM, C=1 |
| URL | 162,740 / 36,664 / 35,274 | 138,219 / 29,727 / 29,756 | 0.98112 | 0.98045 | Logistic regression, C=4 |

## Held-out results

| Task | Test size | Accuracy | False-positive rate | False-negative rate | True negative / false positive / false negative / true positive |
| --- | ---: | ---: | ---: | ---: | --- |
| English SMS spam | 777 | 98.46% | 0.29% | 10.87% | 683 / 2 / 10 / 82 |
| URL phishing | 35,274 | 98.11% | 0.47% | 3.82% | 20,187 / 96 / 572 / 14,419 |

| Held-out class | Support | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: |
| Ordinary SMS | 685 | 98.56% | 99.71% | 99.13% |
| Spam SMS | 92 | 97.62% | 89.13% | 93.18% |
| Legitimate URL | 20,283 | 97.24% | 99.53% | 98.37% |
| Phishing URL | 14,991 | 99.34% | 96.18% | 97.74% |

Every one of the 36,051 held-out predictions matched the lightweight serving code. A second training run from the pinned archives reproduced both release checksums on the verification machine.

| Version 2026.12-v1 | Artifact bytes | SHA-256 |
| --- | ---: | --- |
| SMS | 316,502 | `410d4c2df449d9b396dd4fa17a8bacf5fa97f2ad4ffc07f67604fe162c28cb76` |
| URL | 1,373 | `60692ea9f388b473d9706fd3a09f05ac6c2e72c221a8071a3c18dd0942dfb70b` |

Predictions use the sign of the decision margin and appear as an informational source. The app shows no fraud probability. OCR confidence measures reading quality only. Dataset metrics do not measure how often the complete product will correctly classify an individual scam.

## Reproduce on Windows

From the extracted project root, use a separate environment and output directory. Training downloads the two pinned archives from UCI when they are absent and checks both hashes. The application environment and shipped model files are independent of this experiment.

```powershell
py -3.12 -m venv .venv-train
.\.venv-train\Scripts\python.exe -m pip install -r .\backend\requirements-dev.txt -r .\backend\ml\requirements.txt
Push-Location .\backend
..\.venv-train\Scripts\python.exe -m pytest -q ml\check_preparation.py
..\.venv-train\Scripts\python.exe -m ml.train --cache ..\training-data --output ..\training-output
Get-FileHash ..\training-output\sms.json, ..\training-output\url.json -Algorithm SHA256
Pop-Location
```

For an offline rebuild, place the official archives in `training-data\sms.zip` and `training-data\url.zip`. Run the same training command. Numerical libraries on different CPU/OS builds can produce small floating-point differences. Compare the reported split counts, metrics and inference parity before reviewing an alternative artifact. Production accepts only the shipped checksums. All synthetic test fixtures and benchmark inputs are separate from these datasets.
