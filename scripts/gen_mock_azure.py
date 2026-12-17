"""Generate the deterministic mock Azure fixtures under data/mock_azure/.

Run once (python scripts/gen_mock_azure.py) and commit the JSON. No randomness:
daily series come from sin() waves so re-running yields identical files.
The runtime (app/mock_azure.py) only reads the JSON; day 0 of each series is
anchored to "today - 90 days" at request time.
"""
import json
import math
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "mock_azure"
DAYS = 90
LOC = "eastus"
SUB_A = "11111111-1111-4111-8111-111111111111"
SUB_B = "22222222-2222-4222-8222-222222222222"
SUBS = {SUB_A: "Contoso Production", SUB_B: "Contoso Dev-Test"}
RGS = {SUB_A: ["rg-prod-web", "rg-prod-data", "rg-prod-aks"], SUB_B: ["rg-dev-apps", "rg-dev-storage"]}

resources: dict[str, list] = {s: [] for s in SUBS}
costs: dict[str, list] = {s: [] for s in SUBS}
metrics: dict[str, dict] = {}
advisor: dict[str, list] = {s: [] for s in SUBS}


# vm size -> (cores, memory GB)
VM_SIZES = {"Standard_B2s": (2, 4), "Standard_D2s_v5": (2, 8), "Standard_D4s_v5": (4, 16), "Standard_D8s_v5": (8, 32),
            "Standard_D16s_v5": (16, 64), "Standard_E4s_v5": (4, 32), "Standard_D2as_v5": (2, 8), "Standard_D4as_v5": (4, 16)}

def rid(sub, rg, ns, typ, name):
    return f"/subscriptions/{sub}/resourceGroups/{rg}/providers/{ns}/{typ}/{name}"


def wave(i, base, amp, phase):
    v = base * (1 + amp * math.sin(i * 0.9 + phase) + 0.5 * amp * math.sin(i * 0.31 + phase * 2))
    if i % 7 in (5, 6):  # weekend dip
        v *= 0.85
    return max(v, 0.0)


def series(base, amp, phase, cap=None):
    out = [round(wave(i, base, amp, phase), 2) for i in range(DAYS)]
    return [min(v, cap) for v in out] if cap else out


def add(sub, rg, ns, typ, name, *, sku=None, props=None, kind=None, daily=0.0, service="", meter="",
        mets=None, tags=None, managed_by=None, rtype=None):
    i = rid(sub, rg, ns, typ, name)
    r = {"id": i, "name": name, "type": f"{ns}/" + "/".join(typ.split("/")[::2]), "location": LOC, "tags": tags or {"env": "prod" if sub == SUB_A else "dev"},
         "properties": props or {}}
    if sku:
        r["sku"] = sku
    if kind:
        r["kind"] = kind
    if managed_by:
        r["managedBy"] = managed_by
    resources[sub].append(r)
    if daily:
        ph = len(resources[sub]) * 0.7
        costs[sub].append({"id": i, "type": r["type"].lower(), "rg": rg, "service": service, "meter": meter or service,
                           "daily": [round(v, 4) for v in series(daily, 0.06, ph)]})
    if mets:
        metrics[i.lower()] = {
            m: {"avg": series(avg, 0.12, len(metrics) * 0.5 + k), "max": series(mx, 0.15, len(metrics) * 0.5 + k + 1)}
            for k, (m, (avg, mx)) in enumerate(mets.items())
        }
    return i


def vm(sub, rg, name, size, cpu, cpu_max, daily, disk_gb=128, tags=None):
    avail = VM_SIZES[size][1] * 2**30 * (1 - min(90, 10 + cpu * 1.1) / 100)
    vid = rid(sub, rg, "Microsoft.Compute", "virtualMachines", name)
    add(sub, rg, "Microsoft.Compute", "virtualMachines", name, tags=tags, daily=daily,
        service="Virtual Machines", meter="Virtual Machines",
        props={"vmId": f"vm-{name}", "provisioningState": "Succeeded",
               "hardwareProfile": {"vmSize": size},
               "storageProfile": {"osDisk": {"osType": "Linux", "name": f"{name}_osdisk", "diskSizeGB": disk_gb,
                                             "managedDisk": {"storageAccountType": "Premium_LRS"}}},
               "networkProfile": {"networkInterfaces": []}},
        mets={"Percentage CPU": (cpu, cpu_max), "Available Memory Bytes": (avail, avail * 1.15),
              "Network In Total": (3.0e8, 9.0e8), "Network Out Total": (2.0e8, 6.0e8),
              "Disk Read Bytes": (4.0e6, 3.0e7), "Disk Write Bytes": (6.0e6, 4.0e7)})
    add(sub, rg, "Microsoft.Compute", "disks", f"{name}_osdisk", managed_by=vid, sku={"name": "Premium_LRS", "tier": "Premium"},
        daily=round(disk_gb * 0.0017, 3), service="Storage", meter="Premium SSD Managed Disks",
        props={"diskSizeGB": disk_gb, "diskState": "Attached", "provisioningState": "Succeeded", "osType": "Linux",
               "timeCreated": "2024-03-01T10:00:00Z", "diskIOPSReadWrite": 500, "diskMBpsReadWrite": 100,
               "creationData": {"createOption": "FromImage"}},
        mets={"Composite Disk Read Operations/sec": (12, 60), "Composite Disk Write Operations/sec": (18, 80)})


def orphan_disk(sub, rg, name, gb, sku, rate):
    add(sub, rg, "Microsoft.Compute", "disks", name, sku={"name": sku, "tier": sku.split("_")[0]},
        daily=round(gb * rate, 3), service="Storage", meter=f"{sku} Managed Disks",
        props={"diskSizeGB": gb, "diskState": "Unattached", "provisioningState": "Succeeded",
               "timeCreated": "2024-01-15T08:00:00Z", "lastOwnershipUpdateTime": "2024-06-01T08:00:00Z",
               "creationData": {"createOption": "Empty"}},
        mets={"Composite Disk Read Operations/sec": (0, 0), "Composite Disk Write Operations/sec": (0, 0)})


def plan(sub, rg, name, tier, size, workers, daily, cpu, mem):
    pid = add(sub, rg, "Microsoft.Web", "serverfarms", name, kind="app", daily=daily, service="Azure App Service",
              sku={"name": size, "tier": tier, "size": size, "family": size[0], "capacity": workers},
              props={"status": "Ready", "provisioningState": "Succeeded", "numberOfWorkers": workers,
                     "numberOfSites": 2, "reserved": False, "maximumNumberOfWorkers": 30},
              mets={"CpuPercentage": (cpu, cpu * 2), "MemoryPercentage": (mem, mem * 1.4)})
    return pid


def webapp(sub, rg, name, plan_id, daily=0.0):
    add(sub, rg, "Microsoft.Web", "sites", name, kind="app",
        props={"state": "Running", "serverFarmId": plan_id, "hostNames": [f"{name}.azurewebsites.net"],
               "httpsOnly": True, "siteConfig": {"alwaysOn": True}},
        mets={"Requests": (400, 900), "Http5xx": (0.2, 2)})


# ---------------------------------------------------------------- Production
a = SUB_A
vm(a, "rg-prod-web", "vm-web-01", "Standard_D4s_v5", 54, 88, 7.4)
vm(a, "rg-prod-web", "vm-web-02", "Standard_D4s_v5", 49, 83, 7.4)
vm(a, "rg-prod-web", "vm-api-01", "Standard_D2s_v5", 36, 71, 3.7)
vm(a, "rg-prod-data", "vm-batch-idle", "Standard_D8s_v5", 2.1, 4.8, 14.8, disk_gb=256, tags={"env": "prod", "owner": "batch-team"})
vm(a, "rg-prod-data", "vm-legacy-idle", "Standard_E4s_v5", 3.4, 6.9, 10.6, tags={"env": "prod", "owner": "legacy"})
vm(a, "rg-prod-data", "vm-report-01", "Standard_D4s_v5", 27, 64, 7.4)
orphan_disk(a, "rg-prod-data", "disk-orphan-data-01", 512, "Premium_LRS", 0.0042)
orphan_disk(a, "rg-prod-data", "disk-orphan-backup-02", 1024, "Premium_LRS", 0.0042)
orphan_disk(a, "rg-prod-web", "disk-orphan-old-03", 256, "StandardSSD_LRS", 0.0021)
p1 = plan(a, "rg-prod-web", "plan-prod-web", "PremiumV3", "P3v3", 3, 28.5, 7.5, 22)  # oversized
p2 = plan(a, "rg-prod-web", "plan-prod-api", "PremiumV3", "P1v3", 2, 8.9, 46, 58)
webapp(a, "rg-prod-web", "app-storefront", p1)
webapp(a, "rg-prod-web", "app-admin", p1)
webapp(a, "rg-prod-web", "app-orders-api", p2)
srv = add(a, "rg-prod-data", "Microsoft.Sql", "servers", "sqlsrv-prod-eus", kind="v12.0", daily=0,
          props={"fullyQualifiedDomainName": "sqlsrv-prod-eus.database.windows.net", "version": "12.0",
                 "state": "Ready", "administratorLogin": "sqladmin", "publicNetworkAccess": "Enabled"})
for dbn, sk, cap, cpu, daily in (("db-orders", "GP_Gen5", 8, 6.5, 42.0), ("db-catalog", "GP_Gen5", 4, 31, 21.0)):
    add(a, "rg-prod-data", "Microsoft.Sql", f"servers/sqlsrv-prod-eus/databases", dbn, daily=daily,
        service="SQL Database", meter="SQL Database vCore", kind="v12.0,user,vcore",
        sku={"name": f"{sk}_{cap}", "tier": "GeneralPurpose", "family": "Gen5", "capacity": cap},
        props={"status": "Online", "provisioningState": "Succeeded", "maxSizeBytes": 268435456000,
               "currentServiceObjectiveName": f"{sk}_{cap}", "zoneRedundant": False},
        mets={"cpu_percent": (cpu, cpu * 2.2), "storage_percent": (38, 41), "dtu_consumption_percent": (cpu, cpu * 2)})
add(a, "rg-prod-data", "Microsoft.DocumentDB", "databaseAccounts", "cosmos-prod-orders", kind="GlobalDocumentDB",
    daily=36.0, service="Azure Cosmos DB", meter="Azure Cosmos DB",
    props={"provisioningState": "Succeeded", "databaseAccountOfferType": "Standard", "documentEndpoint": "https://cosmos-prod-orders.documents.azure.com:443/",
           "enableMultipleWriteLocations": False, "consistencyPolicy": {"defaultConsistencyLevel": "Session"},
           "locations": [{"locationName": "East US", "failoverPriority": 0}], "capabilities": []},
    mets={"NormalizedRUConsumption": (5.5, 22), "ProvisionedThroughput": (10000, 10000), "TotalRequests": (1.2e5, 4e5)})
add(a, "rg-prod-data", "Microsoft.Storage", "storageAccounts", "stproddata01", kind="StorageV2", daily=11.2,
    service="Storage", meter="Storage", sku={"name": "Standard_GRS", "tier": "Standard"},
    props={"accessTier": "Hot", "provisioningState": "Succeeded", "supportsHttpsTrafficOnly": True,
           "minimumTlsVersion": "TLS1_2", "allowBlobPublicAccess": False, "primaryEndpoints": {"blob": "https://stproddata01.blob.core.windows.net/"}},
    mets={"UsedCapacity": (4.8e12, 4.9e12), "Transactions": (2000, 9000), "Egress": (1e9, 4e9)})
add(a, "rg-prod-data", "Microsoft.Storage", "storageAccounts", "stprodarchive01", kind="StorageV2", daily=6.4,
    service="Storage", meter="Storage", sku={"name": "Standard_RAGRS", "tier": "Standard"},
    props={"accessTier": "Hot", "provisioningState": "Succeeded", "supportsHttpsTrafficOnly": True,
           "minimumTlsVersion": "TLS1_2", "allowBlobPublicAccess": False},
    mets={"UsedCapacity": (2.6e12, 2.6e12), "Transactions": (12, 60), "Egress": (1e6, 5e6)})
add(a, "rg-prod-aks", "Microsoft.ContainerService", "managedClusters", "aks-prod-eus", daily=0,
    sku={"name": "Base", "tier": "Standard"}, kind="Base",
    props={"provisioningState": "Succeeded", "kubernetesVersion": "1.29.4", "dnsPrefix": "aks-prod",
           "nodeResourceGroup": "MC_rg-prod-aks_aks-prod-eus_eastus", "powerState": {"code": "Running"},
           "agentPoolProfiles": [{"name": "system", "count": 3, "vmSize": "Standard_D4s_v5", "mode": "System", "osType": "Linux",
                                  "enableAutoScaling": False, "orchestratorVersion": "1.29.4", "powerState": {"code": "Running"}},
                                 {"name": "user1", "count": 4, "vmSize": "Standard_D8s_v5", "mode": "User", "osType": "Linux",
                                  "enableAutoScaling": False, "orchestratorVersion": "1.29.4", "powerState": {"code": "Running"}}]},
    mets={"node_cpu_usage_percentage": (17, 39), "node_memory_working_set_percentage": (41, 58)})
costs[a].append({"id": rid(a, "rg-prod-aks", "Microsoft.ContainerService", "managedClusters", "aks-prod-eus"),
                 "type": "microsoft.containerservice/managedclusters", "rg": "rg-prod-aks", "service": "Azure Kubernetes Service",
                 "meter": "Azure Kubernetes Service", "daily": series(2.4, 0.04, 0.3)})
costs[a].append({"id": rid(a, "rg-prod-aks", "Microsoft.Compute", "virtualMachineScaleSets", "aks-user1-vmss"),
                 "type": "microsoft.compute/virtualmachinescalesets", "rg": "rg-prod-aks", "service": "Virtual Machines",
                 "meter": "Virtual Machines", "daily": series(41.0, 0.05, 0.8)})
add(a, "rg-prod-web", "Microsoft.Network", "publicIPAddresses", "pip-web-01", sku={"name": "Standard", "tier": "Regional"},
    daily=0.12, service="Virtual Network", meter="Public IP Addresses",
    props={"ipAddress": "20.10.0.11", "publicIPAllocationMethod": "Static", "provisioningState": "Succeeded",
           "ipConfiguration": {"id": rid(a, "rg-prod-web", "Microsoft.Network", "networkInterfaces", "nic-web-01") + "/ipConfigurations/ipconfig1"}})
add(a, "rg-prod-web", "Microsoft.Network", "publicIPAddresses", "pip-orphan-01", sku={"name": "Standard", "tier": "Regional"},
    daily=0.12, service="Virtual Network", meter="Public IP Addresses",
    props={"ipAddress": "20.10.0.99", "publicIPAllocationMethod": "Static", "provisioningState": "Succeeded"})

# ---------------------------------------------------------------- Dev/Test
b = SUB_B
vm(b, "rg-dev-apps", "vm-dev-01", "Standard_D4s_v5", 1.6, 3.9, 7.4)
vm(b, "rg-dev-apps", "vm-dev-02", "Standard_B2s", 12, 35, 1.0)
vm(b, "rg-dev-apps", "vm-test-oversized", "Standard_D16s_v5", 5.8, 14, 29.6, disk_gb=512)
vm(b, "rg-dev-apps", "vm-build-01", "Standard_D4s_v5", 21, 77, 7.4)
orphan_disk(b, "rg-dev-storage", "disk-old-restore", 256, "StandardSSD_LRS", 0.0021)
orphan_disk(b, "rg-dev-apps", "disk-orphan-dev-02", 128, "Premium_LRS", 0.0042)
p3 = plan(b, "rg-dev-apps", "plan-dev", "PremiumV3", "P2v3", 2, 11.8, 3.2, 17)  # oversized
webapp(b, "rg-dev-apps", "app-dev-storefront", p3)
webapp(b, "rg-dev-apps", "app-dev-api", p3)
add(b, "rg-dev-apps", "Microsoft.Sql", "servers", "sqlsrv-dev-eus", kind="v12.0",
    props={"fullyQualifiedDomainName": "sqlsrv-dev-eus.database.windows.net", "version": "12.0", "state": "Ready", "publicNetworkAccess": "Enabled"})
add(b, "rg-dev-apps", "Microsoft.Sql", "servers/sqlsrv-dev-eus/databases", "db-dev", daily=9.5, service="SQL Database",
    meter="SQL Database vCore", kind="v12.0,user,vcore",
    sku={"name": "GP_Gen5_4", "tier": "GeneralPurpose", "family": "Gen5", "capacity": 4},
    props={"status": "Online", "provisioningState": "Succeeded", "maxSizeBytes": 107374182400, "currentServiceObjectiveName": "GP_Gen5_4"},
    mets={"cpu_percent": (2.4, 9), "storage_percent": (12, 13), "dtu_consumption_percent": (2.4, 9)})
add(b, "rg-dev-storage", "Microsoft.DocumentDB", "databaseAccounts", "cosmos-dev-orders", kind="GlobalDocumentDB", daily=14.0,
    service="Azure Cosmos DB", meter="Azure Cosmos DB",
    props={"provisioningState": "Succeeded", "databaseAccountOfferType": "Standard", "consistencyPolicy": {"defaultConsistencyLevel": "Session"},
           "locations": [{"locationName": "East US", "failoverPriority": 0}], "capabilities": []},
    mets={"NormalizedRUConsumption": (2.1, 9), "ProvisionedThroughput": (4000, 4000), "TotalRequests": (9000, 3e4)})
add(b, "rg-dev-storage", "Microsoft.Storage", "storageAccounts", "stdevlogs01", kind="StorageV2", daily=2.8, service="Storage",
    meter="Storage", sku={"name": "Standard_LRS", "tier": "Standard"},
    props={"accessTier": "Hot", "provisioningState": "Succeeded", "supportsHttpsTrafficOnly": True, "minimumTlsVersion": "TLS1_2"},
    mets={"UsedCapacity": (6.0e11, 6.1e11), "Transactions": (300, 1200), "Egress": (2e8, 9e8)})
add(b, "rg-dev-storage", "Microsoft.Storage", "storageAccounts", "stdevbackup01", kind="StorageV2", daily=1.9, service="Storage",
    meter="Storage", sku={"name": "Standard_GRS", "tier": "Standard"},
    props={"accessTier": "Hot", "provisioningState": "Succeeded", "supportsHttpsTrafficOnly": True, "minimumTlsVersion": "TLS1_2"},
    mets={"UsedCapacity": (3.1e11, 3.1e11), "Transactions": (4, 20), "Egress": (1e5, 9e5)})
add(b, "rg-dev-apps", "Microsoft.ContainerService", "managedClusters", "aks-dev-eus", sku={"name": "Base", "tier": "Free"}, kind="Base",
    props={"provisioningState": "Succeeded", "kubernetesVersion": "1.29.4", "nodeResourceGroup": "MC_rg-dev-apps_aks-dev-eus_eastus",
           "powerState": {"code": "Running"},
           "agentPoolProfiles": [{"name": "nodepool1", "count": 2, "vmSize": "Standard_D4s_v5", "mode": "System", "osType": "Linux",
                                  "enableAutoScaling": False, "orchestratorVersion": "1.29.4", "powerState": {"code": "Running"}}]},
    mets={"node_cpu_usage_percentage": (6.5, 15), "node_memory_working_set_percentage": (28, 36)})
costs[b].append({"id": rid(b, "rg-dev-apps", "Microsoft.ContainerService", "managedClusters", "aks-dev-eus"),
                 "type": "microsoft.containerservice/managedclusters", "rg": "rg-dev-apps", "service": "Azure Kubernetes Service",
                 "meter": "Azure Kubernetes Service", "daily": series(14.8, 0.05, 1.1)})
add(b, "rg-dev-apps", "Microsoft.Network", "publicIPAddresses", "pip-orphan-dev", sku={"name": "Standard", "tier": "Regional"},
    daily=0.12, service="Virtual Network", meter="Public IP Addresses",
    props={"ipAddress": "20.20.0.77", "publicIPAllocationMethod": "Static", "provisioningState": "Succeeded"})
add(b, "rg-dev-apps", "Microsoft.Network", "publicIPAddresses", "pip-dev-lb", sku={"name": "Standard", "tier": "Regional"},
    daily=0.12, service="Virtual Network", meter="Public IP Addresses",
    props={"ipAddress": "20.20.0.12", "publicIPAllocationMethod": "Static", "provisioningState": "Succeeded",
           "ipConfiguration": {"id": rid(b, "rg-dev-apps", "Microsoft.Network", "loadBalancers", "lb-dev") + "/frontendIPConfigurations/fe1"}})


# ---------------------------------------------------------------- Advisor
def adv(sub, res_id, name, rtype, problem, solution, savings, impact="Medium", typeid="e10b1381-5f0a-47ff-8c7b-37bd4eaea707"):
    advisor[sub].append({
        "id": f"{res_id}/providers/Microsoft.Advisor/recommendations/{name}", "name": name,
        "type": "Microsoft.Advisor/recommendations",
        "properties": {"category": "Cost", "impact": impact, "impactedField": rtype, "impactedValue": res_id.rsplit("/", 1)[-1],
                       "lastUpdated": "2026-01-01T00:00:00Z", "recommendationTypeId": typeid,
                       "shortDescription": {"problem": problem, "solution": solution},
                       "resourceMetadata": {"resourceId": res_id},
                       "extendedProperties": {"savingsAmount": str(savings), "savingsCurrency": "USD", "annualSavingsAmount": str(savings * 12)}}})


adv(a, rid(a, "rg-prod-data", "Microsoft.Compute", "virtualMachines", "vm-batch-idle"), "adv-vm-batch-idle",
    "Microsoft.Compute/virtualMachines", "Right-size or shutdown underutilized virtual machines",
    "Shut down or resize to a smaller SKU", 380.0, "High")
adv(a, rid(a, "rg-prod-data", "Microsoft.Compute", "virtualMachines", "vm-legacy-idle"), "adv-vm-legacy-idle",
    "Microsoft.Compute/virtualMachines", "Right-size or shutdown underutilized virtual machines",
    "Shut down or resize to a smaller SKU", 190.0, "Medium")
adv(b, rid(b, "rg-dev-apps", "Microsoft.Compute", "virtualMachines", "vm-test-oversized"), "adv-vm-test-oversized",
    "Microsoft.Compute/virtualMachines", "Right-size or shutdown underutilized virtual machines",
    "Resize to Standard_D4s_v5", 640.0, "High")

OUT.mkdir(parents=True, exist_ok=True)
subs = [{"id": f"/subscriptions/{s}", "subscriptionId": s, "displayName": n, "state": "Enabled",
         "tenantId": "00000000-0000-4000-8000-000000000000",
         "subscriptionPolicies": {"locationPlacementId": "Public_2014-09-01", "quotaId": "EnterpriseAgreement_2014-09-01", "spendingLimit": "Off"}}
        for s, n in SUBS.items()]
rgs = {s: [{"id": f"/subscriptions/{s}/resourceGroups/{g}", "name": g, "type": "Microsoft.Resources/resourceGroups", "location": LOC,
            "properties": {"provisioningState": "Succeeded"}} for g in gl] for s, gl in RGS.items()}
retail = []
for sku, price in (("Standard_D2s_v5", 0.096), ("Standard_D4s_v5", 0.192), ("Standard_D8s_v5", 0.384), ("Standard_D16s_v5", 0.768),
                   ("Standard_E4s_v5", 0.252), ("Standard_B2s", 0.0416), ("Standard_D2as_v5", 0.086), ("Standard_D4as_v5", 0.172)):
    retail.append({"currencyCode": "USD", "retailPrice": price, "unitPrice": price, "armRegionName": LOC, "location": "US East",
                   "productName": f"Virtual Machines {sku.split('_')[1][0]}sv5 Series", "skuName": sku.replace("Standard_", "").replace("_", " "),
                   "serviceName": "Virtual Machines", "serviceFamily": "Compute", "unitOfMeasure": "1 Hour", "type": "Consumption", "priceType": "Consumption",
                   "meterName": sku.replace("Standard_", "").replace("_", " "), "armSkuName": sku, "isPrimaryMeterRegion": True})
vm_sizes = [{"name": n, "numberOfCores": c, "memoryInMB": g * 1024, "maxDataDiskCount": c * 4, "osDiskSizeInMB": 1047552, "resourceDiskSizeInMB": g * 2048} for n, (c, g) in VM_SIZES.items()]
vm_skus = [{"resourceType": "virtualMachines", "name": n, "tier": "Standard", "size": n.split("_", 1)[1], "family": "standard" + n.split("_")[1][0] + "Sv5Family", "locations": [LOC], "capabilities": [{"name": "vCPUs", "value": str(c)}, {"name": "MemoryGB", "value": str(g)}]} for n, (c, g) in VM_SIZES.items()]
for fname, obj in (("subscriptions", subs), ("resource_groups", rgs), ("resources", resources), ("costs", costs),
                   ("metrics", metrics), ("advisor", advisor), ("retail_prices", retail), ("vm_sizes", vm_sizes), ("vm_skus", vm_skus)):
    (OUT / f"{fname}.json").write_text(json.dumps(obj, separators=(",", ":"), sort_keys=True))
print({s: len(r) for s, r in resources.items()}, sum(len(v) for v in resources.values()), "resources")
