import os
import base64
from kubernetes import client, config
from kubernetes.client.exceptions import ApiException
#
# manage droplets on kubernetes as pod/service/gateway-routes instead of container and nginx
# requirement is nginx-gateway installed on k8s cluster
#
try:
	config.load_incluster_config()
	apps = client.AppsV1Api()
	core = client.CoreV1Api()
	custom = client.CustomObjectsApi()
except Exception as e:
	print(f"can't load kubernetes, maybe because we are in docker ?..")
# check for current namespace
def current_namespace(default="default"):
    try:
        with open("/var/run/secrets/kubernetes.io/serviceaccount/namespace") as f:
            return f.read().strip()
    except FileNotFoundError:
        return default


def create_pod_app(name: str, image: str, port: int, path: str, namespace: str, token: str, secret: str, mem_limit: str, cpu_shares: int, env: dict[str, str] | None = None):
  # dict -> liste au format Kubernetes
  container_envs = [{"name": k, "value": str(v)} for k, v in env.items()]

  instance_id = name.replace("flowcase_generated_", "", 1)
  print(f"INFO_K8S: create pod/svc/http route for: {name}:{port} with image: {image}")
  name = name.replace("_", "-").lower() # _ are not allowed in pod names
  try:
    labels = {"app.kubernetes.io/managed-by": "flowcase-web", "instance": name}
    if not token: # container part
      dep = apps.create_namespaced_deployment(namespace, {
        "metadata": {"name": name, "labels": labels},
        "spec": {
          "replicas": 1,
          "selector": {"matchLabels": {"instance": name}},
          "template": {
            "metadata": {"labels": labels},
            "spec": {
              "containers": [{
                "env": container_envs,
                "name": "app",
                "image": image,
                "ports": [
                  {"name": "vnc",     "containerPort": 6901, "protocol": "TCP"},
                  {"name": "audio",   "containerPort": 4901, "protocol": "TCP"},
                  {"name": "uploads", "containerPort": 4902, "protocol": "TCP"},
                ],
                "resources": {
                  "requests": {"cpu": f"{cpu_shares}", "memory": mem_limit},
                  "limits": {"cpu": f"{cpu_shares}", "memory": mem_limit},
                },
                "volumeMounts": [
                  {"name": "tls","mountPath": "/tls","readOnly": True},
                  {"name": "openssl-wrapper", "mountPath": "/usr/local/bin/openssl","subPath": "openssl", "readOnly": True},
                ],
              }],
              "volumes": [
                {"name": "tls", "secret": {"secretName": "flowcase-desktop-cert"}},
                {"name": "openssl-wrapper", "configMap": {"name": "flowcase-kasm-openssl","defaultMode": 0o755}},
              ],
	    },
          },
        },
      })
    else: # guac part
      dep = apps.create_namespaced_deployment(namespace, {
        "metadata": {"name": name, "labels": labels},
        "spec": {
          "replicas": 1,
          "selector": {"matchLabels": {"instance": name}},
          "template": {
            "metadata": {"labels": labels},
            "spec": {
              "containers": [{
                "env": container_envs,
                "name": "app",
                "image": image,
                "ports": [{"containerPort": port}],
                "resources": {
                  "requests": {"cpu": f"{cpu_shares}", "memory": mem_limit},
                  "limits": {"cpu": f"{cpu_shares}", "memory": mem_limit},
                },
              }],
            },
          },
        },
      })
    # The Deployment is owner on other objects :
    # remove it remove Service and HTTPRoute (garbage collection)
    owner = [{"apiVersion": "apps/v1", "kind": "Deployment",
              "name": name, "uid": dep.metadata.uid}]
    # Create the associate service
    if not token: # container part
     core.create_namespaced_service(namespace, {
       "metadata": {"name": name, "labels": labels, "ownerReferences": owner},
       "spec": {"selector": {"instance": name},
               "ports": [
                 {"name": "vnc",     "port": 6901, "targetPort": "vnc"},
                 {"name": "audio",   "port": 4901, "targetPort": "audio"},
                 {"name": "uploads", "port": 4902, "targetPort": "uploads"},
               ],
       },
     })
    else: # guac part
     core.create_namespaced_service(namespace, {
       "metadata": {"name": name, "labels": labels, "ownerReferences": owner},
       "spec": {"selector": {"instance": name},
                 "ports": [{"port": port, "targetPort": port}]
       },
     })

## some mini func to use below to build httproute
    def rewrite(to):
      return {"type": "URLRewrite", "urlRewrite": {"path": {
              "type": "ReplacePrefixMatch", "replacePrefixMatch": to}}}
    def rule(prefix, to, port, websocket=False):
      filters = [ext_auth, rewrite(to), basic_auth] + ([long_ws] if websocket else [])
      return {"matches": [{"path": {"type": "PathPrefix", "value": prefix}}],
              "filters": filters,
              "backendRefs": [{"name": name, "port": port}]}
## build httproute for guac (rdp/ssh/vnc)
    if token != "":
     base = f"/desktop/{instance_id}/vnc"
     ext_auth = {
       "type": "ExternalAuth",
       "externalAuth": {
         "protocol": "HTTP",
         "backendRef": {"name": "flowcase-web", "namespace": namespace, "port": 5000},
         "http": {
           "path": f"/droplet_connect/{instance_id}",
           "allowedHeaders": ["Cookie", "Authorization"],
         },
       },
     }
     custom.create_namespaced_custom_object(
       "gateway.networking.k8s.io", "v1", namespace, "httproutes", {
          "apiVersion": "gateway.networking.k8s.io/v1",
          "kind": "HTTPRoute",
          "metadata": {"name": name, "labels": labels, "ownerReferences": owner},
          "spec": {
            "hostnames": ["flowcase.medipole.pri"],
            "parentRefs": [{"name": "flowcase-gateway", "namespace": namespace}],
            "rules": [
              { # location /desktop/{id}/vnc/
                "matches": [{"path": {"type": "PathPrefix", "value": base}}],
                "filters": [ext_auth, rewrite("/")],
                "backendRefs": [{"name": name, "port": port}],
              },
              { # location /desktop/{id}/vnc/websockify
                "matches": [{"path": {"type": "PathPrefix",
                             "value": f"{base}/websockify"}}],
                "filters": [
                  ext_auth,
                  rewrite("/websockify/"),
                  {"type": "ExtensionRef", "extensionRef": {
                   "group": "gateway.nginx.org",
                   "kind": "SnippetsFilter",
                   "name": "websocket-long"}},
                ],
                "backendRefs": [{"name": name, "port": port}],
              },
            ],
          },
       }
     )
## build httproute for containers (here the route is on tls
## Équivalent of "proxy_pass https://..." : the Gateway speak TLS to Service
## need to do this because containers connection request thru tls, and gateway routing need certificate
## instead of docker nginx access
    else:
     base = f"/desktop/{instance_id}"
     auth_header = base64.b64encode(b"flowcase_user:" + secret.encode()).decode()
     ext_auth = {"type": "ExternalAuth", "externalAuth": {
       "protocol": "HTTP",
       "backendRef": {"name": "flowcase-web-tls", "port": 5443},
       "http": {"path": f"/droplet_connect/{instance_id}",
                "allowedHeaders": ["Cookie", "Authorization"]},
     }}
     basic_auth = {"type": "RequestHeaderModifier", "requestHeaderModifier": {
       "set": [{"name": "Authorization", "value": f"Basic {auth_header}"}]}}
     long_ws = {"type": "ExtensionRef", "extensionRef": {
      "group": "gateway.nginx.org", "kind": "SnippetsFilter", "name": "websocket-long"}}
     custom.create_namespaced_custom_object(
       "gateway.networking.k8s.io", "v1", namespace, "httproutes", {
         "apiVersion": "gateway.networking.k8s.io/v1",
         "kind": "HTTPRoute",
         "metadata": {"name": name, "labels": labels, "ownerReferences": owner},
         "spec": {
           "hostnames": ["flowcase.medipole.pri"],
           "parentRefs": [{"name": "flowcase-gateway", "namespace": namespace}],
           "rules": [
             rule(f"{base}/vnc",            "/",            6901),
             rule(f"{base}/vnc/websockify", "/websockify/", 6901, websocket=True),
             rule(f"{base}/audio",          "/",            4901, websocket=True),
             rule(f"{base}/uploads",        "/",            4902),
           ],
       },
     })

     custom.create_namespaced_custom_object(
       "gateway.networking.k8s.io", "v1", namespace, "backendtlspolicies", {
         "apiVersion": "gateway.networking.k8s.io/v1",
         "kind": "BackendTLSPolicy",
         "metadata": {"name": name, "labels": labels, "ownerReferences": owner},
         "spec": {
           "targetRefs": [{"group": "", "kind": "Service", "name": name}],
           "validation": {
             "caCertificateRefs": [{"group": "", "kind": "Secret", "name": "flowcase-desktop-ca"}],
             "hostname": "flowcase-desktop",
         },
       },
     })


  except Exception as e:
    print(f"Error create_pod_app: {e}")


def delete_pod_app(name: str):
	print(f"delete_pod_app: {name}")
	name = name.replace("_", "-").lower()
	try:
		apps.delete_namespaced_deployment(name, current_namespace(), propagation_policy="Foreground")
	except Exception as e:
		print(f"Error: {e}")



# Raisons d'attente qui indiquent une vraie erreur (et pas un simple démarrage en cours)
ERROR_REASONS = {
 "ErrImagePull",
 "ImagePullBackOff",
 "InvalidImageName",
 "CrashLoopBackOff",
 "CreateContainerConfigError",
 "CreateContainerError",
 "RunContainerError",
}

def get_app_status(name: str, namespace: str) -> dict:
 name = name.replace("_", "-").lower()
 try:
   dep = apps.read_namespaced_deployment(name, namespace)
 except ApiException as e:
   if e.status == 404:
     return {"state": "not_found", "message": "Application inexistante"}
   raise
 desired = dep.spec.replicas or 0
 ready = dep.status.ready_replicas or 0
 pods = core.list_namespaced_pod(current_namespace(), label_selector=f"instance={name}").items
 pod_infos = []
 error = None
 for pod in pods:
   info = {"name": pod.metadata.name, "phase": pod.status.phase,
           "restarts": 0, "reason": None, "message": None}
   for cs in pod.status.container_statuses or []:
     info["restarts"] += cs.restart_count
     if cs.state.waiting:
       info["reason"] = cs.state.waiting.reason
       info["message"] = cs.state.waiting.message
     elif cs.state.terminated:
       info["reason"] = cs.state.terminated.reason
       info["message"] = cs.state.terminated.message
   # Pod non planifiable (ressources insuffisantes, quota...)
   for cond in pod.status.conditions or []:
     if cond.type == "PodScheduled" and cond.status == "False":
       info["reason"], info["message"] = cond.reason, cond.message
   if info["reason"] in ERROR_REASONS or pod.status.phase == "Failed":
     error = info
   pod_infos.append(info)

 if desired > 0 and ready >= desired:
   state = "running"
 elif error:
   state = "error"
 elif desired == 0:
   state = "stopped"
 else:
   state = "starting"
 return {
   "state": state,                      # running / starting / error / stopped / not_found
   "ready": f"{ready}/{desired}",
   "message": error["message"] if error else None,
   "reason": error["reason"] if error else None,
   "pods": pod_infos,
 }

#ns = os.environ.get("USER_APPS_NAMESPACE") or current_namespace()
#print ("namespace: " + ns)
#create_pod_app("flowcase-guacamole", "flowcaseweb/flowcase-guac:develop", 6901, "", "flowcase")
#delete_pod_app("flowcase-guacamode", "flowcase")
