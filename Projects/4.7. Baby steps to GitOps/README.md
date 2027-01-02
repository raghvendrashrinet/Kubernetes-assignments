# Baby steps to GitOps

## Image placeholders and Kustomize

The Deployment manifests use `PINGPONG_IMAGE` and `LOGOUT_IMAGE` as image
placeholders. These are labels for Kustomize to find; they are not image names
that Kubernetes can pull.

The `images` section in the root `kustomization.yaml` maps each placeholder to
an image repository and tag:

```text
Deployment manifest             kustomization.yaml
image: PINGPONG_IMAGE  -------> name: PINGPONG_IMAGE
                                newName: raghvendrashrinet/projects
                                newTag: pingpong4.1
                                          |
                                          | kustomize build .
                                          v
Rendered Deployment
image: raghvendrashrinet/projects:pingpong4.1
```

`LOGOUT_IMAGE` is mapped the same way. The GitHub Actions workflow builds and
pushes both applications with commit-specific tags, then updates the image
entries in `kustomization.yaml`. Kustomize renders those entries into the final
image names. Argo CD does not build images; it watches Git, renders Kustomize,
and syncs the rendered manifests to the cluster.

## Push-to-deploy flow

The GitHub repository is configured as the source for the Argo CD
`Application`. A push to `main` starts the GitHub Actions workflow. After it
builds and pushes the images, the workflow commits the updated image tags to
the repository. Argo CD then detects that commit and syncs the rendered
manifests to the cluster:

```text
Push to main
    |
    v
GitHub Actions builds and pushes images
    |
    v
Workflow commits updated tags to kustomization.yaml
    |
    v
Argo CD detects the Git commit
    |
    v
Kustomize renders manifests; Argo CD syncs the cluster
```

Argo CD periodically polls Git by default. A GitHub webhook can be configured
to notify Argo CD sooner; the workflow does not need to deploy directly to the
cluster.

## Argo CD setup

1. Install Argo CD in the cluster and configure repository credentials if the
   GitHub repository is private.
2. Set the GitHub Actions secrets `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN`
   to an account that can push the `projects` Docker Hub repository.
3. From the repository root, create the Argo CD application:

   ```sh
   kubectl apply -f "Kubernetes/Chapter-5 GitOps and friends/4.7. Baby steps to GitOps/argocd/application.yaml"
   ```

The `baby-steps-to-gitops` application tracks this directory on `main` and
automatically syncs changes, prunes removed resources, and corrects cluster
drift. Argo CD renders the root `kustomization.yaml`; do not apply the
Deployment manifests directly because their placeholders must be replaced
first.
