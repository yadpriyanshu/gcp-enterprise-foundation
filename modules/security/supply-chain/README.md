# supply-chain

Creates container image repositories, controls who can pull and push, and limits which images clusters may run.

- **Inputs:** `project_id`, `location`, `labels`, `vulnerability_scanning`, `repositories`, a map of names to `readers` and `writers`, and optional `cluster_projects` and `allowed_images`.
- **Outputs:** `repository_urls`, `protected_cluster_projects`.
- **Image rules:** clusters in `cluster_projects` refuse every image that is not from these repositories, from `allowed_images` or part of Google's own system. Refusals are logged.
- **Fixed tags:** a tag cannot be moved to another image, so moving tags such as `latest` do not work. Use a new tag for every build.
- **Scanning:** needs the Container Scanning API. Google lists $0.26 for each new image ([source](https://cloud.google.com/artifact-analysis/pricing)).
- **Permanent:** Terraform cannot delete a repository. Old images are never cleaned up, so storage grows.
- **Not included:** signing images and refusing unsigned ones. The rules check where an image comes from, not who built it.
- **Example:** [examples/basic](examples/basic/main.tf). **Status:** unit tested; not deployed.
