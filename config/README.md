# Config

```
config/
├── examples/    committed: public sample config used by tests and the staging stack
│   ├── profile.yaml
│   ├── companies.csv
│   └── resumes/backend.txt
└── local/       git-ignored: YOUR real profile, company list and resumes (same layout)
```

Start your own copy:

```powershell
Copy-Item -Recurse config\examples\* config\local\
```

Then edit `config/local/profile.yaml`, replace the resume with your 3 real ones (plain text), and list them under `resumes:`. In production this folder is synced to the private S3 config bucket (see the Phase 1 go-live runbook).

**`companies.csv` columns:** `id,name,ats,board,cities,tier,search`
- `ats`: `greenhouse` · `lever` · `ashby` · `smartrecruiters` · `workday`
- `board`: the company's board name; for Workday, `host|site` (for example `nvidia.wd5.myworkdayjobs.com|NVIDIAExternalCareerSite`)
- `cities`: `;`-separated offices among your target cities
- `tier`: `watchlist` (checked every 3 min) or `normal` (every 30 min)
- `search`: optional search text (Workday only), for example `India`
