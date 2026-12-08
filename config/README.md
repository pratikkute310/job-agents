# Config

```
config/
├── examples/    committed: public sample config, used by tests
│   ├── profile.yaml
│   ├── companies.csv
│   └── resumes/backend.txt
└── local/       git-ignored: YOUR real profile, company list and resumes (same layout)
```

Start your own copy:

```powershell
Copy-Item -Recurse config\examples\* config\local\
```

Then edit `config/local/profile.yaml`, replace the resume with your real ones (plain text, for example one Node.js and one Java version), and list them under `resumes:`.

**`companies.csv` columns:** `id,name,ats,board,cities,tier,search`
- `ats`: `greenhouse` · `lever` · `ashby` · `smartrecruiters` · `workday`
- `board`: the company's board name; for Workday, `host|site` (for example `nvidia.wd5.myworkdayjobs.com|NVIDIAExternalCareerSite`)
- `cities`: `;`-separated offices among your target cities
- `tier`: `watchlist` or `normal`; every listed company is scanned with each saved search
- `search`: optional search text (Workday only), for example `India`
