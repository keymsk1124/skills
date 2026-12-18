#!/usr/bin/env ruby
# frozen_string_literal: true

# Validate a model-routing.yml file.
# Usage: ruby validate.rb [--assist-json] [path]

require "date"
require "json"
require "yaml"

assist_json = ARGV.delete("--assist-json")
path = ARGV[0] || ENV["MODEL_ROUTING_CONFIG"] || File.expand_path("~/.agents/model-routing.yml")

EFFORTS = %w[minimal low medium high xhigh max ultra].freeze
FORMS = %w[subscription api local].freeze
KINDS = %w[native cli subagent_oar manual].freeze
SELECTS = %w[first all cross_vendor].freeze
VENDOR_FILTERS = %w[any different_from_author].freeze
ON_LIMIT = %w[fallback stop].freeze
ASSIST_MODES = %w[off shadow on].freeze

errors = []
warnings = []

def mapping?(value)
  value.is_a?(Hash)
end

def string?(value)
  value.is_a?(String) && !value.strip.empty?
end

def list?(value)
  value.is_a?(Array)
end

# Resolve assist.mode, falling back to assist.enabled when mode is absent.
# YAML 1.1 reads an unquoted off or on as a boolean; map it back to the word.
def assist_mode(assist)
  mode = assist.fetch("mode") { assist["enabled"] ? "on" : "off" }
  { false => "off", true => "on" }.fetch(mode, mode)
end

unless File.exist?(path)
  warn "FAIL: config not found: #{path}"
  exit 1
end

begin
  root = YAML.safe_load(File.read(path), permitted_classes: [Date, Time, Symbol], aliases: true)
rescue Psych::SyntaxError => e
  warn "FAIL: YAML syntax error at line #{e.line}: #{e.problem}"
  exit 1
rescue Psych::DisallowedClass => e
  warn "FAIL: YAML contains a disallowed object (#{e.message}). Quote dates and other scalars."
  exit 1
end

unless mapping?(root)
  warn "FAIL: top level must be a mapping"
  exit 1
end

errors << "version must be 1" unless root["version"] == 1

%w[defaults accounts models agents targets policies roles].each do |key|
  errors << "#{key} is required" unless root.key?(key)
end

defaults = mapping?(root["defaults"]) ? root["defaults"] : {}
accounts = mapping?(root["accounts"]) ? root["accounts"] : {}
models = mapping?(root["models"]) ? root["models"] : {}
agents = mapping?(root["agents"]) ? root["agents"] : {}
targets = mapping?(root["targets"]) ? root["targets"] : {}
policies = mapping?(root["policies"]) ? root["policies"] : {}
roles = list?(root["roles"]) ? root["roles"] : []
allocation = mapping?(root["allocation"]) ? root["allocation"] : {}

errors << "defaults must be a mapping" unless mapping?(root["defaults"])
errors << "accounts must be a mapping" unless mapping?(root["accounts"])
errors << "models must be a mapping" unless mapping?(root["models"])
errors << "agents must be a mapping" unless mapping?(root["agents"])
errors << "targets must be a mapping" unless mapping?(root["targets"])
errors << "policies must be a mapping" unless mapping?(root["policies"])
errors << "roles must be a list" unless list?(root["roles"])
errors << "allocation must be a mapping when present" if root.key?("allocation") && !mapping?(root["allocation"])

# agents first: accounts, models, and targets refer to them
agents.each do |id, agent|
  unless mapping?(agent)
    errors << "agents.#{id} must be a mapping"
    next
  end

  errors << "agents.#{id}.kind must be one of #{KINDS.join(', ')}" unless KINDS.include?(agent["kind"])

  if agent["kind"] == "cli"
    errors << "agents.#{id}.command is required for kind: cli" unless string?(agent["command"])
    if string?(agent["command"]) && !agent["command"].include?("{slug}")
      errors << "agents.#{id}.command must contain {slug}"
    end
  end

  next unless agent["from_dsh"]

  adapter = agent["from_dsh"]
  unless mapping?(adapter)
    errors << "agents.#{id}.from_dsh must be a mapping"
    next
  end
  unless adapter["kind"] == "subagent_oar"
    errors << "agents.#{id}.from_dsh.kind must be subagent_oar"
  end
  if adapter.key?("runtime_by_effort")
    unless mapping?(adapter["runtime_by_effort"])
      errors << "agents.#{id}.from_dsh.runtime_by_effort must be a mapping"
    else
      adapter["runtime_by_effort"].each do |effort, runtime|
        errors << "agents.#{id}.from_dsh.runtime_by_effort.#{effort}: unknown effort" unless EFFORTS.include?(effort)
        errors << "agents.#{id}.from_dsh.runtime_by_effort.#{effort}: runtime must be a string" unless string?(runtime)
      end
    end
  end
  if adapter.key?("default_runtime") && !string?(adapter["default_runtime"])
    errors << "agents.#{id}.from_dsh.default_runtime must be a string"
  end
end

accounts.each do |id, account|
  unless mapping?(account)
    errors << "accounts.#{id} must be a mapping"
    next
  end

  errors << "accounts.#{id}.provider is required" unless string?(account["provider"])
  unless FORMS.include?(account["form"])
    errors << "accounts.#{id}.form must be one of #{FORMS.join(', ')}"
  end

  if account.key?("agents")
    unless list?(account["agents"])
      errors << "accounts.#{id}.agents must be a list"
    else
      account["agents"].each do |agent_id|
        errors << "accounts.#{id}.agents: unknown agent #{agent_id.inspect}" unless agents.key?(agent_id)
      end
    end
  end

  if account.key?("signals") && !list?(account["signals"])
    errors << "accounts.#{id}.signals must be a list"
  end

  %w[plan billing].each do |field|
    errors << "accounts.#{id}.#{field} must be a string" if account.key?(field) && !string?(account[field])
  end
end

models.each do |id, model|
  unless mapping?(model)
    errors << "models.#{id} must be a mapping"
    next
  end

  account_id = model["account"]
  errors << "models.#{id}.account is required" unless string?(account_id)
  errors << "models.#{id}.account #{account_id.inspect} does not exist" if string?(account_id) && !accounts.key?(account_id)

  if model.key?("vendor") && !string?(model["vendor"])
    errors << "models.#{id}.vendor must be a string"
  end

  efforts = model["efforts"]
  if !list?(efforts) || efforts.empty?
    errors << "models.#{id}.efforts must be a non-empty list"
  else
    efforts.each do |effort|
      errors << "models.#{id}.efforts: unknown effort #{effort.inspect}" unless EFFORTS.include?(effort)
    end
    ordered = efforts.sort_by { |effort| EFFORTS.index(effort) || EFFORTS.length }
    errors << "models.#{id}.efforts must be in ascending order" unless efforts == ordered
  end

  slugs = model["slugs"]
  if !mapping?(slugs) || slugs.empty?
    errors << "models.#{id}.slugs must be a non-empty mapping"
  else
    slugs.each do |agent_id, slug|
      errors << "models.#{id}.slugs: unknown agent #{agent_id.inspect}" unless agents.key?(agent_id)
      errors << "models.#{id}.slugs.#{agent_id} must be a string" unless string?(slug)
    end
  end
end

targets.each do |id, target|
  unless mapping?(target)
    errors << "targets.#{id} must be a mapping"
    next
  end

  agent_id = target["agent"]
  model_id = target["model"]
  agent = agents[agent_id]
  model = models[model_id]

  errors << "targets.#{id}.agent #{agent_id.inspect} does not exist" unless agent
  errors << "targets.#{id}.model #{model_id.inspect} does not exist" unless model
  next unless agent && model

  slugs = model["slugs"].is_a?(Hash) ? model["slugs"] : {}
  unless slugs.key?(agent_id)
    errors << "targets.#{id}: agent #{agent_id.inspect} has no slug for model #{model_id.inspect}"
  end

  efforts = model["efforts"].is_a?(Array) ? model["efforts"] : []
  unless efforts.include?(target["effort"])
    errors << "targets.#{id}.effort #{target['effort'].inspect} is not in #{model_id}.efforts (#{efforts.join(', ')})"
  end

  account = accounts[model["account"]]
  allowed = account && account["agents"]
  if list?(allowed) && !allowed.empty? && !allowed.include?(agent_id)
    errors << "targets.#{id}: agent #{agent_id.inspect} is not allowed on account #{model['account'].inspect}"
  end

  if target.key?("runtime") && !string?(target["runtime"])
    errors << "targets.#{id}.runtime must be a string"
  end
end

policies.each do |id, policy|
  unless mapping?(policy)
    errors << "policies.#{id} must be a mapping"
    next
  end

  unless ON_LIMIT.include?(policy["on_limit"])
    errors << "policies.#{id}.on_limit must be one of #{ON_LIMIT.join(', ')}"
  end

  chain = policy["chain"]
  if !list?(chain)
    errors << "policies.#{id}.chain must be a list"
  else
    chain.each do |target_id|
      errors << "policies.#{id}.chain: unknown target #{target_id.inspect}" unless targets.key?(target_id)
    end
    if policy["on_limit"] == "fallback" && chain.empty?
      errors << "policies.#{id}: on_limit: fallback needs a non-empty chain"
    end
    if policy["on_limit"] == "stop" && !chain.empty?
      warnings << "policies.#{id}: chain is ignored because on_limit is stop"
    end
  end

  if policy.key?("max_hops") && !(policy["max_hops"].is_a?(Integer) && policy["max_hops"] >= 0)
    errors << "policies.#{id}.max_hops must be a non-negative integer"
  end

  if policy.key?("require_different_vendor") && ![true, false].include?(policy["require_different_vendor"])
    errors << "policies.#{id}.require_different_vendor must be true or false"
  end

  if policy.key?("fallback_forms")
    forms = policy["fallback_forms"]
    if !list?(forms)
      errors << "policies.#{id}.fallback_forms must be a list"
    else
      forms.each do |form|
        errors << "policies.#{id}.fallback_forms: unknown form #{form.inspect}" unless FORMS.include?(form)
      end
    end
  end
end

role_ids = {}
roles.each_with_index do |role, index|
  unless mapping?(role)
    errors << "roles[#{index}] must be a mapping"
    next
  end

  id = role["id"]
  if string?(id)
    errors << "roles[#{index}].id #{id.inspect} is duplicated" if role_ids[id]
    role_ids[id] = true
  else
    errors << "roles[#{index}].id is required"
  end

  errors << "roles[#{index}].when is required" unless string?(role["when"])

  policy_id = role["policy"]
  errors << "roles[#{index}].policy is required" unless string?(policy_id)
  errors << "roles[#{index}].policy #{policy_id.inspect} does not exist" if string?(policy_id) && !policies.key?(policy_id)

  use = role["use"]
  uses =
    if use.is_a?(Array)
      use
    elsif use.is_a?(String)
      [use]
    else
      []
    end

  if !use.is_a?(Array) && !use.is_a?(String)
    errors << "roles[#{index}].use must be a target id or a list of target ids"
  elsif uses.empty?
    errors << "roles[#{index}].use must not be empty"
  else
    uses.each do |target_id|
      errors << "roles[#{index}].use: unknown target #{target_id.inspect}" unless targets.key?(target_id)
    end
  end

  select = role["select"] || "first"
  unless SELECTS.include?(select)
    errors << "roles[#{index}].select must be one of #{SELECTS.join(', ')}"
  end

  if select == "all" && uses.length < 2
    warnings << "roles[#{index}]: select: all with one target is a one-seat panel"
  end

  if select == "cross_vendor" && uses.length < 2
    warnings << "roles[#{index}]: select: cross_vendor needs at least two targets"
  end

  vendor = role["vendor"] || "any"
  unless VENDOR_FILTERS.include?(vendor)
    errors << "roles[#{index}].vendor must be one of #{VENDOR_FILTERS.join(', ')}"
  end

  if role.key?("read_only") && ![true, false].include?(role["read_only"])
    errors << "roles[#{index}].read_only must be true or false"
  end
end

unless string?(defaults["role"])
  errors << "defaults.role is required"
else
  errors << "defaults.role #{defaults['role'].inspect} does not exist" unless role_ids[defaults["role"]]
end

if defaults.key?("max_hops") && !(defaults["max_hops"].is_a?(Integer) && defaults["max_hops"] >= 0)
  errors << "defaults.max_hops must be a non-negative integer"
end

if defaults.key?("cooldown") && !string?(defaults["cooldown"])
  errors << "defaults.cooldown must be a duration string such as 5h or 90m"
end

if defaults.key?("rate_cooldown") && !string?(defaults["rate_cooldown"])
  errors << "defaults.rate_cooldown must be a duration string such as 15m"
end

if defaults.key?("confirm_cross_form") && ![true, false].include?(defaults["confirm_cross_form"])
  errors << "defaults.confirm_cross_form must be true or false"
end

if defaults.key?("fallback_forms")
  forms = defaults["fallback_forms"]
  if !list?(forms)
    errors << "defaults.fallback_forms must be a list"
  else
    forms.each do |form|
      errors << "defaults.fallback_forms: unknown form #{form.inspect}" unless FORMS.include?(form)
    end
  end
end

if allocation.any?
  floor = allocation["effort_floor"] || "low"
  ceiling = allocation["effort_ceiling"] || "xhigh"

  unless EFFORTS.include?(floor)
    errors << "allocation.effort_floor must be one of #{EFFORTS.join(', ')}"
  end
  unless EFFORTS.include?(ceiling)
    errors << "allocation.effort_ceiling must be one of #{EFFORTS.join(', ')}"
  end

  if EFFORTS.include?(floor) && EFFORTS.include?(ceiling) && EFFORTS.index(floor) > EFFORTS.index(ceiling)
    errors << "allocation.effort_floor must not be above effort_ceiling"
  end

  if allocation.key?("effort_adjust")
    rules = allocation["effort_adjust"]
    if !list?(rules)
      errors << "allocation.effort_adjust must be a list"
    else
      rules.each_with_index do |rule, index|
        unless mapping?(rule)
          errors << "allocation.effort_adjust[#{index}] must be a mapping"
          next
        end
        errors << "allocation.effort_adjust[#{index}].when is required" unless string?(rule["when"])
        unless rule["delta"].is_a?(Integer)
          errors << "allocation.effort_adjust[#{index}].delta must be an integer"
        end
      end
    end
  end
end

assist = root.fetch("assist", { "enabled" => false })
if !mapping?(assist)
  errors << "assist must be a mapping"
elsif root.key?("assist")
  errors << "assist.enabled must be true or false" unless [true, false].include?(assist["enabled"])
  if assist.key?("mode")
    mode = assist_mode(assist)
    if !ASSIST_MODES.include?(mode)
      errors << "assist.mode must be one of #{ASSIST_MODES.join(', ')}"
    elsif [true, false].include?(assist["enabled"]) && assist["enabled"] != (mode == "on")
      errors << "assist.enabled must be #{mode == 'on'} when assist.mode is #{mode}"
    end
  end
  threshold = assist["threshold"]
  unless threshold.is_a?(Numeric) && threshold.finite? && threshold.between?(0, 1)
    errors << "assist.threshold must be a number from 0 to 1"
  end
  conditions = assist["delegate_when"]
  unless list?(conditions) && conditions.any? && conditions.all? { |s| string?(s) }
    errors << "assist.delegate_when must be a non-empty list of non-empty strings"
  end
  errors << "assist reserves the role id other" if role_ids.key?("other")
  errors << "assist supports up to 254 roles" if roles.size > 254
  adjustments = allocation.fetch("effort_adjust", [])
  if list?(conditions) && list?(adjustments) && conditions.size + adjustments.size > 999
    errors << "assist supports up to 999 effort and delegation conditions combined"
  end
end

if errors.empty?
  if assist_json
    puts JSON.generate(
      assist: assist.merge("mode" => assist_mode(assist)),
      roles: roles.to_h { |role| [role["id"], role["when"]] },
      effort_adjust: allocation.fetch("effort_adjust", []),
      signals: accounts.transform_values { |account| account.fetch("signals", []).map(&:to_s) }
    )
    exit 0
  end
  puts "OK  #{path}"
  puts "    #{accounts.length} accounts, #{models.length} models, #{targets.length} targets, " \
       "#{policies.length} policies, #{roles.length} roles"
  warnings.each { |warning| puts "WARN #{warning}" }
  exit 0
else
  puts "FAIL #{path}"
  errors.each { |error| puts "  - #{error}" }
  warnings.each { |warning| puts "  WARN #{warning}" }
  exit 1
end
