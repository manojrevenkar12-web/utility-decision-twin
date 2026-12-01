# Namespace, operator tokens and the Helm release on an existing cluster (on-premises or a sovereign cloud).
# No cloud-provider resources: the site owns the cluster, the registry and the model endpoint.

terraform {
  required_version = ">= 1.6"
  required_providers {
    kubernetes = { source = "hashicorp/kubernetes", version = "~> 2.31" }
    helm       = { source = "hashicorp/helm", version = "~> 2.14" }
  }
}

variable "kubeconfig" {
  type    = string
  default = "~/.kube/config"
}
variable "namespace" {
  type    = string
  default = "udt"
}
variable "registry" {
  type        = string
  description = "Site registry holding the mirrored images from images.txt"
}
variable "operator_tokens" {
  type        = map(object({ user = string, role = string }))
  sensitive   = true
  description = "Bearer token -> user and role (viewer, planner, admin)"
  validation {
    condition     = alltrue([for t in values(var.operator_tokens) : contains(["viewer", "planner", "admin"], t.role)])
    error_message = "role must be viewer, planner or admin"
  }
}
variable "llm_base_url" {
  type    = string
  default = ""
}
variable "llm_cidr" {
  type    = string
  default = ""
}

provider "kubernetes" {
  config_path = var.kubeconfig
}
provider "helm" {
  kubernetes {
    config_path = var.kubeconfig
  }
}

resource "kubernetes_namespace" "udt" {
  metadata {
    name   = var.namespace
    labels = { "pod-security.kubernetes.io/enforce" = "restricted" }
  }
}

resource "kubernetes_secret" "tokens" {
  metadata {
    name      = "udt-operator-tokens"
    namespace = kubernetes_namespace.udt.metadata[0].name
  }
  data = { UDT_TOKENS = jsonencode(var.operator_tokens) }
}

resource "helm_release" "udt" {
  name      = "udt"
  namespace = kubernetes_namespace.udt.metadata[0].name
  chart     = "${path.module}/../helm/udt"
  set {
    name  = "registry"
    value = var.registry
  }
  set {
    name  = "llm.baseUrl"
    value = var.llm_base_url
  }
  set {
    name  = "llm.cidr"
    value = var.llm_cidr
  }
  depends_on = [kubernetes_secret.tokens]
}
