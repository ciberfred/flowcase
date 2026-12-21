# Flowcase for kubernetes
Flowcase is patched to be used on kubernetes, but instead using docker container way
it use, deployments, services, gateway httproute, secrets and certificates.
the flask app is granted to create/delete deployments, httproute and snipsets
Users could also be managed thru authentik for this we patch and add oidc functions because on k8s world


# Requirements (should be installed in all k8s environements):
- ingress are not longuer used in kubernetes world, now we use gateway api here nginx-gateway
- the gateway need a loadbalancer such as metallb (install it) without this the gateway could not assign an ip to access to the application
- cert-manager need to be installed as https is used to access containers UI

the kubernetes part need the nginx-gateway that could be installed with this thru helm (here the 2.9.2):

```bash
kubectl apply --server-side -f https://raw.githubusercontent.com/nginx/nginx-gateway-fabric/v2.9.2/deploy/crds.yaml
kubectl kustomize "https://github.com/nginx/nginx-gateway-fabric/config/crd/gateway-api/experimental?ref=v2.9.2" | kubectl apply --server-side -f -
helm upgrade nginx-gateway oci://ghcr.io/nginx/charts/nginx-gateway-fabric -n nginx-gateway --version 2.9.2 --reset-then-reuse-values   --set nginxGateway.snippets.enable=true   --set nginxGateway.gwAPIExperimentalFeatures.enable=true
```


# Install
## create namespace
First you need to create a namespace here flowcase is the name:
```bash
kubectl create ns flowcase
```

## Helm install
you will also find chart files to be used with helm in the chart directory.
juste create a flowcaseValue.yaml file to setup/customize the application (see below) 
and use helm :
```bash
helm upgrade --install flowcase "path to chart flowcase directory" <name of your flowcase helm deployment> -n flowcase -f flowcaseValues.yaml
```

### Helm values to help you to configure
| Value | Default | Description |
|-------|---------|-------------|
| host | flowcase (required) | The short name |
| domain | local.pri (required) | the domain for flowcase |
| adminEmail | | |
| storage | 1Gi | the size used for user datas shared accross pods |
| flowcase.image.repository | flowcaseweb/flowcase | |
| flowcase.image.tag | develop | |
| flowcase.image.pullPolicy | IfNotPresent | policy to use for flowcase deployment |
| flowcase.replicaCount | 1 | only one pod |
| flowcase.guac.rdp_security | "nla" | rdp security protocol to use for all rdp droplets |
| flowcase.guac.rdp_tz | "Europe/Paris" | rdp timezone to use for all rdp droplets |
| flowcase.guac.rdp_keyboard_layout | "fr-fr-azerty" | rdp keyboard layout for all rdp droplets |



## check all is good
check service loadbalancer ip (kubectl -n flowcase get svc) and setup your dns or your host file
and enjoy flowcase on k8s :-)
```bash
kubectl -n flowcase get pod,svc,httproute,secret
```

## add entries to your dns
As the chart don't use Nodeport but gateway, you need to setup your dns properly with the IP address given by the gateway pod.
<host>.<domain> = gateway LB ip
authentik.<host>.<domain> = gateway LB ip
or
*.<host>.<domain> = gateway.LB ip

# For developers...
under the wood, nginx don't act as a frontend to gunicorn, it's replaced by the nginx-gateway and httproute.
IN_K8S env variable is set and the python code for kubernetes is used.

But as httproute use https to connect to linux pods, we need to setup a fake/nouse nginx listener that why the flowcase pod get 2 containers.
because when a route use tls, all others subroute managed by the same should have one (patch needed to nginx-gateway !)
When you launch a droplet, the system create a deployment,service and httproute associate to the specificity of the container. 
When you destroy the droplet, the system delete deployment, service and httproute.

rdp/vnc/ssh goes thru the flowcase-guac image as a proxy.
linux containers from registry are connected with kasmvnc (this is why each droplets get a visual connection).

# for Authentik
Authentik is used as login front-end if you rely on ldap/ad or other users sources, it also usefull for MFA

| Variable | Exemple |
|----------|---------|
| FLOWCASE_OIDC_ISSUER | https://authentik.flowcase.local.pri/application/o/flowcase/ |
| FLOWCASE_OIDC_CLIENT_ID | provided by authentik when you create flowcase application |
| FLOWCASE_OIDC_CLIENT_SECRET | given by authentik, should be put in a secret |
| FLOWCASE_OIDC_REDIRECT_URI | http://flowcase.local.pri/auth/oidc/callback |
| FLOWCASE_OIDC_USERNAME_CLAIM | preferred_username by default |
| FLOWCASE_OIDC_BUTTON_LABEL | Sign in with SSO by default |
