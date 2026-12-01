# Troubleshooting

List everything in a namespace:

```bash
kubectl api-resources --verbs=list --namespaced -o name | xargs -n 1 kubectl get --show-kind --ignore-not-found -n <namespace>
```

Namespace stuck in `Terminating` (drops its finalizers, skipping cleanup; last resort):

```bash
kubectl get ns <namespace> -o json | jq '.spec.finalizers = []' | kubectl replace --raw /api/v1/namespaces/<namespace>/finalize -f -
```
