
### Delete Workflow
After the cleanup workflow is present on the default branch (`main`), deleting a remote branch triggers it to delete the matching AKS namespace.

For example, deleting the remote `feature/login` branch deletes the namespace `feature-login`:

```bash
git push origin --delete feature/login
```

A branch slash (`/`) is replaced with a hyphen (`-`) before the namespace name is used. Deleting only a local branch does not trigger the workflow; the deletion must occur on GitHub.

The workflow:

- Runs only for deleted branches, not tags or other Git refs.
- Ignores deletion of `main`.
- Refuses to delete the shared `project` namespace.
- Uses `AZURE_CREDENTIALS` and connects to AKS cluster `myAKSCluster` in resource group `rg1`.

Deleting a namespace removes all Kubernetes resources inside it, so this cleanup is destructive.

