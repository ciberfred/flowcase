{{/*
Create chart name+version as used by chart label
*/}}
{{- define "flowcase.chart" -}}
{{- print "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
metadata labels
*/}}
{{- define "flowcase.labels" -}}
helm.sh/chart: {{ include "flowcase.chart" . }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
{{- end }}

{{/*
selector labels for flowcaseweb
*/}}
{{- define "flowcaseweb.labels" -}}
app.kubernetes.io/name: {{ .Chart.Name }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
selector labels for flowcaseweb
*/}}
{{- define "flowcaseweb.selectors" -}}
app.kubernetes.io/name: {{ .Chart.Name }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
selector labels for docker dind
*/}}
{{- define "flowcasedind.labels" -}}
app.kubernetes.io/name: {{ printf "%s-dind" .Chart.Name }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
selector labels for docker dind
*/}}
{{- define "flowcasedind.selectors" -}}
app.kubernetes.io/name: {{ printf "%s-dind" .Chart.Name }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
selector labels for docker nginx
*/}}
{{- define "flowcaseNginx.labels" -}}
app.kubernetes.io/name: {{ printf "%s-nginx" .Chart.Name }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
selector labels for nginx
*/}}
{{- define "flowcaseNginx.selectors" -}}
app.kubernetes.io/name: {{ printf "%s-nginx" .Chart.Name }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
selector labels for authentik
*/}}
{{- define "flowcaseAuthentik.labels" -}}
app.kubernetes.io/name: {{ printf "%s-authentik" .Chart.Name }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
selector labels for authentik
*/}}
{{- define "flowcaseAuthentik.selectors" -}}
app.kubernetes.io/name: {{ printf "%s-authentik" .Chart.Name }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
selector labels for authentik worker
*/}}
{{- define "flowcaseAuthentikWorker.labels" -}}
app.kubernetes.io/name: {{ printf "%s-authentikWorker" .Chart.Name }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
selector labels for authentik worker
*/}}
{{- define "flowcaseAuthentikWorker.selectors" -}}
app.kubernetes.io/name: {{ printf "%s-authentikWorker" .Chart.Name }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
selector labels for authenik db
*/}}
{{- define "flowcaseDb.labels" -}}
app.kubernetes.io/name: {{ printf "%s-authentikdb" .Chart.Name }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
selector labels for authentik db
*/}}
{{- define "flowcaseDb.selectors" -}}
app.kubernetes.io/name: {{ printf "%s-authentikdb" .Chart.Name }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

