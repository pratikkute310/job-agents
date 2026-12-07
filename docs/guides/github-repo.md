# Guide: GitHub repository settings

Repository: `pratikkute310/job-agents` (public). Public is deliberate: recruiters can read it, Actions minutes are free, and secret scanning is free. No personal data or secrets are ever committed (see [SECURITY.md](../../SECURITY.md)).

## Already done during setup

- Repository created and the project pushed.
- CI (`.github/workflows/ci.yml`) runs on every pull request and on pushes to `main`.
- Dependabot opens weekly update PRs for Python packages and GitHub Actions.
- Commits from this machine use your GitHub **noreply** email (set in this repo's git config), so your personal email isn't published in commit history.

## Do once, after the first CI run is green

In the repository on github.com → **Settings**:

1. **Rules → Rulesets → New branch ruleset**
   - Name: `protect-main`; Enforcement: **Active**; Target branches: **Include default branch**.
   - Tick **Restrict deletions**, **Block force pushes**, **Require a pull request before merging** (required approvals: **0**, since you can't approve your own PR), and **Require status checks to pass** → add the check **`test`**.
   - Create.
2. **Code security**: turn on **Dependabot alerts**, **Dependabot security updates**, **Secret scanning** and **Push protection**.
3. **Actions → General → Workflow permissions**: **Read repository contents** (the default). The deploy workflow asks for more itself.
4. On your GitHub account (not the repo) → **Settings → Emails**: tick **Keep my email addresses private** and **Block command line pushes that expose my email**.

## Later, at Phase 1 Task 17

- **Settings → Environments → New environment** `prod` → **Required reviewers**: you. Prod deploys then wait for your click.
- **Settings → Secrets and variables → Actions → Variables**: `AWS_DEPLOY_ROLE_ARN`, `TF_STATE_BUCKET`, `ECR_REPOSITORY_URL` (values come from the Terraform bootstrap outputs). These aren't secrets: AWS access uses GitHub OIDC, so there are no AWS keys in GitHub at all.
