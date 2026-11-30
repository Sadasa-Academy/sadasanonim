# sadasanonim (English summary)

Offline document anonymizer for Indonesia's Personal Data Protection Law (UU PDP, Law No. 27/2022)
and ISO/IEC 27001:2022.

![sadasanonim desktop app workflow demo](docs/media/demo.gif)

- Detects personal and sensitive data in **DOCX, XLSX, CSV/TSV, TXT/MD, JSON/JSONL** using labels,
  validated patterns (NIK structure, Luhn, NPWP), column headers, and dictionaries. Optional NER model planned.
- Replaces it **without breaking formatting**: Office files are edited at the XML level, so styles,
  tables, formulas, hidden sheets, charts, and pivots survive.
- Techniques: redaction, partial masking, generalization, consistent pseudonyms, synthetic values, HMAC.
- **Reversible pseudonymization** via an encrypted `.snvault` (AES-256-GCM + Argon2id).
- **No network access**: an in-process kill switch blocks TCP/UDP; on macOS the app is sandboxed without
  network entitlements.
- Audit reports (HTML/JSON) contain counts, structural locations, and hashes — never the personal data itself.

```bash
pip install -e ".[dev]"
sadasanonim pindai report.docx      # scan; commands are Indonesian: pindai, anonimkan, pulihkan, profil, uji-jaringan
sadasanonim anonimkan report.docx data.xlsx -o out/ --vault ~/secure/session.snvault
```

Primary documentation is in Indonesian: see [README.md](README.md). Licensed under Apache-2.0.
