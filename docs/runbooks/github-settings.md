# Act on a settings finding

> **Never run for real.** The check has only been tested against a local imitation of GitHub.

The registry's **Check settings** workflow compares every customer repository with the [baseline](../../baselines/github.yaml) once a day and changes nothing. If something differs, it keeps one issue open in the registry.

**First find out who changed it.** The organization's audit log shows that. A setting that weakens approval may have been changed to push something through, so also look at recent deployments of that customer.

| Finding | Do this |
|---|---|
| A repository, Actions, environment, team or branch rule differs | Repair it with the command below |
| Somebody bypassed the rules | Review what they pushed. It stays listed for a week |
| A secret or deploy key exists | Find what uses it, then delete it. The platform needs none |
| Somebody has access from outside | Remove them, unless the customer's approval team explains it |
| An extra team has access | Remove it |
| `repository.id` or `owner.id` differs | **Urgent.** The repository was replaced or moved. Ask the customer to [cut off access](../../bootstrap/README.md#cutting-off-the-platform-team) until it is explained |
| "Not checked" | The app cannot see the repository, or GitHub does not show the setting. Nothing is known about it |

The repair is the registration command, repeated. It needs an administrator of the repository. It sets everything again, and never removes people, extra teams, secrets or keys:

```bash
GH_TOKEN="$(gh auth token)" uv run foundationctl customer register customer.yaml --owner ORG --contact support@customer.example --apply
```

To check one customer by hand, from a checkout of the registry:

```bash
GH_TOKEN="$(gh auth token)" foundationctl registry check . --customer CUSTOMER
```

GitHub hides who may bypass the branch rules from the daily check. **An administrator should run this command once a quarter,** because it then compares that list too. The daily check still reports each use of such a permission.
