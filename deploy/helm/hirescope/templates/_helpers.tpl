{{- define "hirescope.fullname" -}}
{{- if contains .Chart.Name .Release.Name -}}
{{- .Release.Name | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- printf "%s-%s" .Release.Name .Chart.Name | trunc 63 | trimSuffix "-" -}}
{{- end -}}
{{- end -}}

{{- define "hirescope.tag" -}}
{{- .Values.image.tag | default .Chart.AppVersion -}}
{{- end -}}

{{/* Labels for one component: api, web, ingest or postgres */}}
{{- define "hirescope.selectorLabels" -}}
app.kubernetes.io/name: {{ .root.Chart.Name }}
app.kubernetes.io/instance: {{ .root.Release.Name }}
app.kubernetes.io/component: {{ .component }}
{{- end -}}

{{- define "hirescope.labels" -}}
helm.sh/chart: {{ printf "%s-%s" .root.Chart.Name .root.Chart.Version }}
{{ include "hirescope.selectorLabels" . }}
app.kubernetes.io/version: {{ include "hirescope.tag" .root | quote }}
app.kubernetes.io/managed-by: {{ .root.Release.Service }}
app.kubernetes.io/part-of: hirescope
{{- end -}}

{{- define "hirescope.dbHost" -}}
{{- if .Values.postgres.enabled -}}
{{ include "hirescope.fullname" . }}-postgres
{{- else -}}
{{ required "externalDatabase.host is required when postgres.enabled is false" .Values.externalDatabase.host }}
{{- end -}}
{{- end -}}

{{/* Env shared by the API, the migration init container and the ingest job.
     DATABASE_URL is assembled by Kubernetes from POSTGRES_PASSWORD, so the password never sits in a value. */}}
{{- define "hirescope.backendEnv" -}}
{{- $db := ternary .Values.postgres .Values.externalDatabase .Values.postgres.enabled -}}
- name: APP_ENV
  value: {{ .Values.api.appEnv | quote }}
- name: POSTGRES_PASSWORD
  valueFrom:
    secretKeyRef: { name: {{ .Values.existingSecret }}, key: POSTGRES_PASSWORD }
- name: DATABASE_URL
  value: "postgresql+psycopg://{{ $db.user }}:$(POSTGRES_PASSWORD)@{{ include "hirescope.dbHost" . }}:{{ default 5432 $db.port }}/{{ $db.database }}"
- name: AUTO_CREATE_TABLES
  value: "false"                  # Alembic owns the schema on the cluster
- name: ADZUNA_APP_ID
  valueFrom:
    secretKeyRef: { name: {{ .Values.existingSecret }}, key: ADZUNA_APP_ID, optional: true }
- name: ADZUNA_APP_KEY
  valueFrom:
    secretKeyRef: { name: {{ .Values.existingSecret }}, key: ADZUNA_APP_KEY, optional: true }
{{- end -}}
