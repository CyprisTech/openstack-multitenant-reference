# ADR-0020: Paths into tenants and published shared services

- **Status:** Accepted
- **Date:** 2026-11-30
- **Amended:** 2026-11-30, the administration path listed with the other ways into a tenant (wording only; the decision is unchanged)
- **Deciders:** maintainers
- **Refines:** [ADR-0004](0004-planes-and-isolation.md) (isolation), [ADR-0005](0005-stacks-contracts-and-access.md) (contracts and access), [ADR-0006](0006-exposure.md) (exposure), [ADR-0010](0010-kubernetes-shared-services.md) (shared services)

## Context

Flows in the reference go one way. A consumer calls a shared service; a tenant pushes its metrics ([ADR-0007](0007-monitoring.md)); nothing enters a tenant except through two declared ways: the entry point, on the service address of a published domain ([ADR-0006](0006-exposure.md)), and the administration path, from named administrator addresses to its bastion and Kubernetes API ([ADR-0005](0005-stacks-contracts-and-access.md), D5). And a shared service is never published: [ADR-0010](0010-kubernetes-shared-services.md) keeps the shared and tenant stacks apart so that no single input exposes an internal service on the Internet.

Two needs do not fit:

- **A central service that opens connections into tenants.** A remote desktop portal of a trusted research environment, where researchers reach the instances of their project through the portal and nowhere else; a central bastion; tools that come to the instances (backups, configuration management). Every landing zone of the public clouds offers such a path (a bastion in the hub, identity-aware forwarding, a session manager).
- **A shared service that is also reached from outside.** A single sign-on whose login page is public while the tenants use it internally; the portal above; a registry or a forge used by the tenants and from outside.

Today the reference serves neither: a deployment runs the service twice, or steps out of the model.

## Options considered

1. **A value `shared` for the exposure of the tenant stacks** (`none | direct | entry-point | shared`). Mixes two axes: the role (who reaches the project from inside) and the exposure (who reaches it from outside). It is the option ADR-0010 rejected under another name.
2. **Outbound sessions only.** An agent in each instance dials a relay; the session runs in that tunnel and nothing enters the tenant. Keeps the one-way flows, but puts an agent in every workload (level 4), and most portals and tools connect to their targets. Already possible without any change: the agent's relay is a shared service the tenant consumes. Documented, not the only way.
3. **A bastion in the entry point, or SSH forwarded by it.** The most exposed component becomes the administration door of every tenant; the publication path and the administration path merge; the entry point stops being a router by name with TLS kept in the tenants. Rejected.
4. **Two more declared exceptions, carried by the shared stacks, narrow and tested.** Chosen.

## Decision

### D1 — Flows stay one-way by default; every exception is declared, narrow and tested

The default does not change. A tenant is entered only by the ways it declares: publication through the entry point (ADR-0006), administration from named addresses (ADR-0005, D5), and now the access path (D2); a shared service is reached from outside only by its published entry (D3). Each is declared in the inputs, applied by the security groups of the target, and checked by rows of the isolation test. Nothing changes for a deployment that declares none: the flows, the isolation matrix and the diagrams describe it as they are.

### D2 — The access path: a tenant admits a shared service, on chosen ports

- The target declares who reaches it, as everywhere in the reference: isolation is applied at the target ([ADR-0004](0004-planes-and-isolation.md)), and a shared service already lists its `consumers`. Here the target is the tenant: its stack declares the shared services it admits and the ports, on the internal services plane: `access_from = { <shared service> = [<port>, ...] }`. Absent by default.
- The shared service declares nothing: its stack outputs its source addresses (`access_sources`), as the entry point outputs `publication_sources`. The tenant admits them on the declared ports only. No egress rule is added: the reference filters at the target.
- The path uses the routes the internal services plane already carries from a shared service to the tenants ([plane attachment](../concepts/plane-attachment.md)); a tenant that admits an access path joins that plane, as a consumer does.
- Uses: the portal of a trusted research environment (RDP, SSH, HTTPS into the project's instances), a central bastion, pull tools. The administration of the stacks themselves keeps the named administrator addresses of ADR-0005; a central bastion is one way to provide them.

### D3 — A published shared service: an opt-in entry, separate from the internal one

- The `vm` and `kubernetes` shared stacks gain an optional published entry, off by default: its own service address and port, its own security group, its own ingress on Kubernetes (one Traefik per audience, as ADR-0010 D1 already does). Published through the entry point or with its own public address, as a tenant is (ADR-0006).
- The published entry and the internal entries never share a listener: a route attached to the wrong one cannot publish an internal service.
- The domain is declared like any published domain, in a reviewed change of the deployment repository ([ADR-0011](0011-environments.md)).
- The service is then reached both from outside and by every consumer: the double exposure is stated in the security model as an accepted risk, with its conditions: authentication in the service, a hardened service, the published port only.
- A published shared service that tenants also admit by an access path (D2) is the most exposed combination: from outside, through the portal, into the tenants. It is the layout of a bastion service in the public clouds and of a research portal; it is allowed, and documented as the component whose compromise reaches furthest after the entry point.

### D4 — What the isolation test checks

- Access path: the shared service reaches each tenant that admits it, on the declared ports, and no other port; a tenant that does not admit it is closed to it; the tenants still never reach each other.
- Published shared service: from the entry point, only the published port; from the tenants, only the internal ports; never one for the other.

### D5 — What stays outside the reference

Strong authentication, access opened for the time of a session, session recording, clipboard and transfer controls, the approval of data leaving a project: they belong to the application of the portal (level 3, [ADR-0003](0003-scope-and-boundary.md)). The reference provides the paths and names these as integration points.

## Consequences

- The security model gains rows: the access path and the published shared service in the lateral movement table, with what a compromise of each reaches.
- The isolation matrix and the test gain the rows of D4; the sentences written as absolutes ("the entry point is the only one that reaches the tenants") gain their condition: unless a tenant admits an access path.
- The trusted research environment layout becomes possible without leaving the model: private project tenants, egress through the shared egress, a portal published as a shared service and reaching the projects by an access path.
- Implementation in the `vm` and `kubernetes` shared stacks and the tenant stacks, in `lz` (the new inputs passed between stacks), and in the campaign.
