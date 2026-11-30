# Architecture decision records

An architecture decision record (ADR) captures one significant design decision: its context, the decision itself and its consequences. A Proposed ADR is revised in place. Once Accepted and released, it is no longer edited: a later decision supersedes it with a new ADR.

ADRs record decisions. The living specification (topology, flows, contracts, sizing) is [docs/concepts/architecture.md](../concepts/architecture.md).

| ADR | Title | Status |
|---|---|---|
| [0001](0001-reference-architecture.md) | Scope and structure of the reference architecture | Accepted; D1 refined by 0003 and 0005, D2 by 0004, D4 by 0002, D7 by 0004, D9 by 0012, D2 by 0013; superseded in part by 0006 (D2 for publication, D8) and 0007 (D2 for monitoring) |
| [0002](0002-platform-kubernetes.md) | The `platform` tenant: Kubernetes with Cluster API | Accepted; refined by 0003 (Kubernetes as a tenant type) and 0005 (administration); D5 superseded in part by 0007; lifecycle in scope refined by 0009 |
| [0003](0003-scope-and-boundary.md) | Scope, audience and boundary of the reference | Accepted; D3 and D4 refined by 0009, D3 by 0016 (`isolated` a configuration of `vm`), D4 by 0012, 0015 (IPv6) and 0016 (network services) |
| [0004](0004-planes-and-isolation.md) | Shared planes and isolation between tenants | Accepted; D5 refined by 0012, D1 by 0013; refined by 0020 (access path) |
| [0005](0005-stacks-contracts-and-access.md) | Stacks, contracts between them, and access | Accepted; refined by 0020 (access path) |
| [0006](0006-exposure.md) | Exposure of the tenants | Accepted; supersedes 0001 D2 for publication and D8 for the delivery of routes; refined by 0020 (published shared services) |
| [0007](0007-monitoring.md) | Observability as a push integration point | Accepted; supersedes 0001 D2 and 0002 D5 for monitoring |
| [0008](0008-tenant-certificates.md) | Certificates of the tenants | Accepted (implemented in v0.4.0); refines 0006 D5 |
| [0009](0009-kubernetes-lifecycle.md) | Kubernetes lifecycle, what the landing zone owns | Accepted; refines 0003 D3 and D4; D1 superseded in part by 0017 (administration path) |
| [0010](0010-kubernetes-shared-services.md) | A Kubernetes cluster for shared services | Accepted; refines 0002, 0006, 0008; refined by 0020 (published shared services) |
| [0011](0011-environments.md) | Environments: development, qualification, production | Accepted; refines 0003 and 0005 |
| [0012](0012-resilience-scope.md) | Resilience, what the reference places and what it tests | Accepted; refines 0001 D9, 0003 D4, 0004 D5 |
| [0013](0013-plane-routes-on-a-transit-router.md) | Plane routes on a transit router | Accepted; refines 0001 D2, 0004 D1 |
| [0014](0014-profiles.md) | Two profiles, private cloud and public cloud | Accepted; refines 0003, 0004 D1, 0005, 0012 |
| [0015](0015-ipv6.md) | IPv4 until v1.0, IPv6 as one family per deployment afterwards | Accepted; refines 0003 D4, 0004 |
| [0016](0016-network-services-and-edge-by-level.md) | Network services and the edge, by level | Accepted; refines 0003 D3 and D4, 0004, 0006; supersedes 0006 D3 for the source of the routes |
| [0017](0017-upgrades-between-releases.md) | Upgrades between releases | Accepted; refines 0002, 0009; supersedes 0009 D1 for the administration path |
| [0018](0018-deployment-tool.md) | The campaign becomes the deployment tool | Accepted; refines 0005, 0017 |
| [0020](0020-paths-into-tenants-and-published-shared-services.md) | Paths into tenants and published shared services | Accepted; refines 0004, 0005, 0006, 0010 |

## Writing an ADR

1. Copy [template.md](template.md) to `NNNN-short-title.md` with the next number.
2. Open a pull request with status *Proposed*.
3. Once merged, the status becomes *Accepted*. Add it to the table above.
