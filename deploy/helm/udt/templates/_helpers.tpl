{{- define "udt.labels" -}}
app.kubernetes.io/part-of: udt
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
{{- end }}
{{- define "udt.secctx" -}}
securityContext:
  runAsNonRoot: true
  allowPrivilegeEscalation: false
  readOnlyRootFilesystem: true
  capabilities: {drop: ["ALL"]}
{{- end }}
