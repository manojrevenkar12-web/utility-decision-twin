# 0004. Ship as a verified bundle to a cluster with no internet

Status: accepted

## Context

Water utilities are critical national infrastructure. Operational systems sit on networks without internet access,
and some sites require sovereign hosting.

## Decision

`udt bundle` produces the wheel, settings, snapshot, Helm chart and image list with a sha256 manifest; `verify.sh`
checks it on site. The Helm chart runs non-root, read-only containers and a default-deny NetworkPolicy whose only
egress is DNS, the other udt pods and, if set, the site's own model endpoint CIDR. Terraform creates the namespace
(restricted pod security), the operator token secret and the release on an existing cluster. The operator API keeps a
hash-chained audit log of questions, plan approvals and denied requests.

## Consequences

CI renders the chart, checks the policy, validates Terraform, builds the images and starts the engine container with
`--network none`. Identity is bearer tokens from a secret; a site with OIDC would put its proxy in front.
