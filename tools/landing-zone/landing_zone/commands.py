"""The commands of lz that read a deployment without changing it (plan, status), and the one that
updates its Kubernetes clusters as a whole (update-clusters)."""

import json
import os
import re
from urllib.parse import urlsplit

from . import isolation
from .checks import kubeconfig
from .kube import update_cluster
from .previous import changes

# The Kubernetes stacks of a scenario: their clusters take the stack's manifests through their API.
KUBERNETES = ("shared", "published")


def plan(ctx):
    """Each deployed stack of the scenario planned: what an apply would create, update, replace and
    destroy. The plans are kept in <work>/plans. Returns the lines to print and whether any stack
    would change or failed to plan."""
    plans = ctx.work / "plans"
    plans.mkdir(parents=True, exist_ok=True)
    lines, changed = [], False
    for key in ctx.scenario.stacks:
        stack = ctx.stack(key)
        ctx.tofu.init(stack)
        if not ctx.tofu.deployed(stack):
            lines.append(f"{key:<18} not deployed")
            continue
        out = plans / f"{key}.tfplan"
        cmd = ctx.tofu._cmd(stack, "plan", "-input=false", "-no-color", f"-out={out}", *stack.var_files())
        result = ctx.runner.run(cmd, cwd=ctx.root, env=stack.env(), check=False, quiet=True)
        if ctx.runner.dry_run:
            continue
        (plans / f"{key}.txt").write_text(result.stdout + result.stderr)
        if result.returncode != 0:
            lines.append(f"{key:<18} plan failed (plans/{key}.txt)")
            changed = True
            continue
        show = ctx.runner.run(ctx.tofu._cmd(stack, "show", "-json", str(out)), cwd=ctx.root, env=stack.env(), quiet=True)
        found = changes(json.loads(show.stdout))
        counts = {k: len(v) for k, v in found.items() if v}
        if not counts:
            lines.append(f"{key:<18} no change")
            continue
        changed = True
        lines.append(f"{key:<18} " + ", ".join(f"{n} {k}" for k, n in counts.items()))
        for kind in ("replaced", "destroyed"):
            lines += [f"{'':<18}   {kind}: {address}" for address in found[kind]]
    return lines, changed


# The families of resources lz status counts, each with the objects it shows in parentheses. Load
# balancer pools, members and monitors, and floating IP associations are part of their family
# and counted in the full list only (--resources).
FAMILIES = [
    ("instance", ["openstack_compute_instance_v2"], [("server group", ["openstack_compute_servergroup_v2"])]),
    ("load balancer", ["openstack_lb_loadbalancer_v2"], [("listener", ["openstack_lb_listener_v2"])]),
    ("network", ["openstack_networking_network_v2"], [("subnet", ["openstack_networking_subnet_v2"]),
                                                       ("port", ["openstack_networking_port_v2"])]),
    ("router", ["openstack_networking_router_v2"], [("interface", ["openstack_networking_router_interface_v2"]),
                                                     ("route", ["openstack_networking_router_route_v2"])]),
    ("security group", ["openstack_networking_secgroup_v2"], [("rule", ["openstack_networking_secgroup_rule_v2"])]),
    ("floating IP", ["openstack_networking_floatingip_v2"], []),
    ("DNS zone", ["openstack_dns_zone_v2"], [("record", ["openstack_dns_recordset_v2"])]),
    ("volume", ["openstack_blockstorage_volume_v3", "openstack_blockstorage_volume_v2"], []),
]  # fmt: skip
PARTS = {"openstack_lb_pool_v2", "openstack_lb_member_v2", "openstack_lb_members_v2", "openstack_lb_monitor_v2",
         "openstack_networking_floatingip_associate_v2", "openstack_compute_volume_attach_v2"}  # fmt: skip
NOT_CLOUD = re.compile(r"^(terraform_data|null_resource|random_\w+|local_\w+|tls_\w+|time_\w+)$")
SERVICES = {"compute", "networking", "lb", "dns", "blockstorage", "identity", "images", "objectstorage", "keymanager"}


def resource_type(address):
    """The type of a resource of a state address, or None for a data source."""
    parts = re.sub(r"\[[^\]]*\]", "", address).split(".")
    if "data" in parts[:-2]:
        return None
    return parts[-2] if len(parts) >= 2 else None


def plural(n, name):
    if n == 1:
        return f"1 {name}"
    if name.endswith("y") and not name.endswith(("ay", "ey", "oy")):
        return f"{n} {name[:-1]}ies"
    return f"{n} {name}{'es' if name.endswith(('s', 'sh', 'ch', 'x')) else 's'}"


def readable(kind):
    """A readable name for a type outside the families: openstack_networking_rbac_policy_v2 -> rbac policy."""
    words = re.sub(r"_v\d+$", "", kind).split("_")[1:]
    return " ".join(words[1:] if words and words[0] in SERVICES and len(words) > 1 else words) or kind


def families(addresses):
    """What a state holds, by family: ["3 instances (1 server group)", "1 load balancer (2 listeners)", …].
    Data sources and the objects that are not resources of the cloud are left out."""
    counts = {}
    for address in addresses:
        kind = resource_type(address)
        if kind and not NOT_CLOUD.match(kind):
            counts[kind] = counts.get(kind, 0) + 1
    shown, out = set(PARTS), []
    for name, kinds, subs in FAMILIES:
        n = sum(counts.get(k, 0) for k in kinds)
        inner = []
        for sub, sub_kinds in subs:
            m = sum(counts.get(k, 0) for k in sub_kinds)
            shown.update(sub_kinds)
            if m:
                inner.append(plural(m, sub) if n else plural(m, f"{name} {sub}"))
        shown.update(kinds)
        if n:
            out.append(plural(n, name) + (f" ({', '.join(inner)})" if inner else ""))
        else:
            out += inner
    out += [plural(n, readable(k)) for k, n in sorted(counts.items()) if k not in shown]
    return out


def wrap(head, parts, width=100):
    """head and the parts joined by " · ", on several lines indented under the first part when long."""
    lines, line = [], head
    for part in parts:
        candidate = part if line == head else f"{line} · {part}"
        if line != head and len(candidate) > width:
            lines.append(line)
            line = " " * len(head) + part
        else:
            line = head + part if line == head else candidate
    lines.append(line)
    return lines


def status(ctx, resources=False):
    """What is deployed: each stack of the scenario and its resources by family (from its state, no
    call to the cloud), and the kubeconfig of each cluster. With resources, every address of each
    state. Nothing is planned: lz plan says what would change."""
    lines = []
    width = max([len(k) for k in ctx.scenario.stacks] + [12]) + 2
    for key in ctx.scenario.stacks:
        stack = ctx.stack(key)
        ctx.tofu.init(stack)
        listed = ctx.runner.run(ctx.tofu._cmd(stack, "state", "list"), cwd=ctx.root, env=stack.env(), check=False,
                                quiet=True)  # fmt: skip
        addresses = listed.stdout.split() if listed.returncode == 0 else []
        head = f"{key:<{width}}"
        parts = families(addresses) if addresses else ["not deployed"]
        if key in ctx.options.get("clusters", KUBERNETES) and addresses:
            config = kubeconfig(ctx, key)
            if config.exists():
                parts += [f"kubeconfig {config}", revision_state(ctx, key, config)]
            else:
                parts.append("no kubeconfig yet (its bootstrap instance creates the cluster)")
        lines += wrap(head, parts)
        if resources:
            lines += [" " * width + a for a in addresses if resource_type(a)]
    return lines


def revision_state(ctx, key, config):
    """Whether a cluster runs the revision of its stack (update-cluster.sh writes it in the
    ConfigMap platform/landing-zone once it applied the stack's manifests)."""
    try:
        expected = ctx.value(key, "revision")
    except Exception:
        return "revision unknown (no revision output)"
    found = ctx.runner.run(["kubectl", "--kubeconfig", str(config), "--request-timeout=15s", "-n", "platform", "get",
                            "configmap", "landing-zone", "-o", "jsonpath={.data.revision}"], check=False, quiet=True)  # fmt: skip
    running = found.stdout.strip() if found.returncode == 0 else ""
    if ctx.runner.dry_run or running == expected:
        return "runs its stack's revision"
    return f"behind its stack (runs {running[:12] or 'no recorded revision'}): lz update-clusters"


def update_clusters(ctx):
    """Each deployed cluster of the scenario updated from its stack (update-cluster.sh), as after
    an apply of its stack. Returns the clusters updated."""
    updated = []
    for key in ctx.options.get("clusters", KUBERNETES):
        if ctx.has(key) and ctx.tofu.deployed(ctx.stack(key)) and (ctx.runner.dry_run or kubeconfig(ctx, key).exists()):
            update_cluster(ctx, key, kubeconfig(ctx, key))
            updated.append(key)
    return updated


def members(ctx, config):
    """The members of a deployment with the facts their stacks give, for the isolation rows."""

    def output(key, name, default=None):
        try:
            value = ctx.value(key, name)
        except Exception:  # an output the stack does not have, or a stack not deployed
            return default
        if value is None:
            return default
        if ctx.runner.dry_run and isinstance(default, dict) and not isinstance(value, dict):
            # A placeholder in a dry run: shaped as the output, so that the rows can be listed.
            return {f"{key}-1": value} if name == "instances" else {}
        return value

    found = []
    if ctx.has("entry-point"):
        lb = output("entry-point", "load_balancer", {})
        found.append(isolation.Member(
            name="entry-point", role="entry-point", planes={"publication": "shared", "observability": "tenant"},
            instances=output("entry-point", "instances", {}), bastion=output("entry-point", "bastion"),
            public_address=lb.get("floating_ip") if isinstance(lb, dict) else None))  # fmt: skip
    for kind, role in (("tenants", "tenant"), ("shared-services", "service")):
        for m in config.get(kind, []):
            name = m["name"]
            if m["type"] == "existing":  # a target only, at the addresses it declares; a source if it says how
                probe = m.get("probe", {})
                instances = dict(m.get("probe_addresses", {}))
                if probe.get("host"):
                    instances.setdefault(name, probe["host"])
                found.append(isolation.Member(name=name, role=role, planes=m["planes"], instances=instances,
                                              bastion=probe.get("jump"), consumers=m.get("consumers", [])))  # fmt: skip
                continue
            if not ctx.has(name):
                continue
            service = output(name, "service_address")
            found.append(isolation.Member(
                name=name, role=role, planes=m["planes"], instances=output(name, "instances", {}),
                bastion=output(name, "bastion"), service_address=service.split(":")[0] if service else None,
                services=output(name, "services", {}) if role == "service" else {},
                consumers=m.get("consumers", []), egress=m.get("values", {}).get("egress")))  # fmt: skip
    return found


def receiver_endpoint(ctx):
    """host:port of the metrics receiver, from its URL, or None."""
    try:
        url = urlsplit(ctx.value("receiver", "receiver_url"))
    except Exception:
        return None
    if not url.hostname:
        return None
    return f"{url.hostname}:{url.port or (443 if url.scheme == 'https' else 80)}"


def own_rows(config, found):
    """The adopter's own rows: the file named by [check] rows, each with from (a member, or "local"
    for the machine running lz), to (an address), port and expected ("open" or "closed")."""
    import tomllib  # noqa: PLC0415
    from pathlib import Path  # noqa: PLC0415

    name = config.get("check", {}).get("rows")
    if not name:
        return []
    with open(Path(config["base"]) / name, "rb") as f:
        listed = tomllib.load(f).get("rows", [])
    sources = {m.name: m.source() for m in found}
    out = []
    for r in listed:
        source = isolation.LOCAL if r["from"] == "local" else sources.get(r["from"])
        if source is None:
            raise ValueError(f"[check] rows: {r['from']} is not a member with instances and a bastion")
        out.append(isolation.row(source, isolation.target(r["to"], r.get("label", r["to"])), int(r["port"]),
                                 r["expected"], "own"))  # fmt: skip
    return out


def check(ctx, config):
    """The isolation of the deployment: the rows of its members (isolation.rows), written to
    <work>/isolation-rows.json, then probed by tests/isolation/check.py. Returns the exit code."""
    found = members(ctx, config)
    rows = isolation.rows(found, receiver=receiver_endpoint(ctx))
    rows += own_rows(config, found)
    ctx.work.mkdir(parents=True, exist_ok=True)
    path = ctx.work / "isolation-rows.json"
    path.write_text(json.dumps(rows, indent=2) + "\n")
    print(f"{len(rows)} rows from the configuration: {ctx.runner.shown(str(path))}")
    if ctx.runner.dry_run:
        for r in rows:
            print(f"  {r['source']['label']:<28} {r['target']['label']:<52} {r['port']:>5}  {r['expected']}  ({r['rule']})")
        return 0
    cmd = ["python3", "tests/isolation/check.py", "--rows", str(path), "--user", ctx.setting("ssh_user"),
           "--key", os.path.expanduser(ctx.setting("ssh_key"))]  # fmt: skip
    # The table of the probes, and any error of the test, as they come.
    return ctx.runner.run(cmd, cwd=ctx.root, check=False, stream=True).returncode
