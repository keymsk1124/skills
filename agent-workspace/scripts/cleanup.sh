#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: cleanup.sh [--repo <path>] [--delete [--worktree <absolute path>]... [--simulator <UDID>]...]
  (no options)  List worktrees, simulators, and build artifacts with decisions
  --repo        Target repository (default: current directory); scope only, not ownership proof
  --delete      Remove only explicitly selected targets that pass safety checks
  --worktree    Absolute path of a worktree to remove with --delete (repeatable)
  --simulator   Exact UDID of a simulator to remove with --delete (repeatable)
  -h, --help    Show this help

Reads <repo>/.agents/workspace.yml when present. Without it, checks only Git worktrees
and branches. Worktrees that contain another registered worktree, tool-managed
worktrees, unregistered folders, and build artifacts are listed only. Removing a
worktree also deletes ignored files inside it (for example .env); back up anything you
need first. The script never starts or stops simulators.
EOF
}

repo=.
mode=list
worktree_targets=()
simulator_targets=()
while [ "$#" -gt 0 ]; do
  case "$1" in
    --repo)
      if [ "$#" -lt 2 ] || [ -z "$2" ]; then usage >&2; exit 2; fi
      repo=$2
      shift ;;
    --delete) mode=delete ;;
    --worktree)
      if [ "$#" -lt 2 ] || [ -z "$2" ]; then usage >&2; exit 2; fi
      case "$2" in
        /*) ;;
        *) echo "Error: --worktree requires an absolute path: $2" >&2; exit 2 ;;
      esac
      worktree_targets+=("$2")
      shift ;;
    --simulator)
      if [ "$#" -lt 2 ] || [ -z "$2" ]; then usage >&2; exit 2; fi
      simulator_targets+=("$2")
      shift ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
  shift
done

if [ "$mode" = delete ] && [ "${#worktree_targets[@]}" -eq 0 ] && [ "${#simulator_targets[@]}" -eq 0 ]; then
  echo "Error: --delete requires at least one --worktree <absolute path> or --simulator <UDID>." >&2
  exit 2
fi

# Handle YAML, JSON, and Git NUL-separated paths without turning them into shell code.
exec ruby -EUTF-8 - "$repo" "$mode" "${#worktree_targets[@]}" ${worktree_targets[@]+"${worktree_targets[@]}"} "${#simulator_targets[@]}" ${simulator_targets[@]+"${simulator_targets[@]}"} <<'RUBY'
require "yaml"
require "json"
require "open3"

def run(*args)
  out, _, status = Open3.capture3(*args)
  out if status.success?
rescue SystemCallError
  nil
end

def read_json(*args)
  out = run(*args)
  JSON.parse(out) if out
rescue JSON::ParserError
  nil
end

def canonical(path)
  File.realpath(path)
rescue SystemCallError
  File.expand_path(path)
end

def size(path)
  run("du", "-sh", path)&.split&.first || "unknown"
end

def setting(value, key)
  abort "Config error: #{key} must be a non-empty string" unless value.is_a?(String) && !value.strip.empty? && !value.include?("\0")
  value
end

def strings(array, key)
  abort "Config error: #{key} must be a list of strings" unless array.is_a?(Array)
  array.map { |entry| setting(entry, key) }
end

repo, mode, wt_count, *rest = ARGV
wt_count = wt_count.to_i
worktree_targets = rest.shift(wt_count).map { |path| canonical(path) }.uniq
sim_count = rest.shift.to_i
simulator_targets = rest.shift(sim_count).uniq

root = run("git", "-C", repo, "rev-parse", "--show-toplevel")&.chomp
abort "Error: specify a Git repository." unless root
file = File.join(root, ".agents/workspace.yml")
begin
  config = File.exist?(file) ? (YAML.safe_load(File.read(file)) || {}) : {}
rescue Psych::Exception, SystemCallError => e
  abort "#{file}: #{e.message}"
end
abort "#{file}: config must be a mapping" unless config.is_a?(Hash)
base = setting(config.fetch("base", "main"), "base")
base_ref = "refs/remotes/origin/#{base}"
abort "#{file}: base must name the integration target branch" unless run("git", "check-ref-format", base_ref)
%w[worktrees simulators artifacts].each do |key|
  abort "#{file}: #{key} must be a mapping" unless config.fetch(key, {}).is_a?(Hash)
end

listing = run("git", "-C", root, "worktree", "list", "--porcelain", "-z")
abort "Error: cannot list worktrees." if listing.to_s.empty?
trees = listing.split("\0\0").map do |record|
  record.split("\0").map { |field| field.split(" ", 2).values_at(0, 1) }.to_h
end
main = trees.first.fetch("worktree")
main_canonical = canonical(main)
git = ["git", "-C", main]
paths = trees.map { |tree| tree.fetch("worktree") }
registered = paths.map { |path| canonical(path) }
origin = run(*git, "remote", "get-url", "origin")&.chomp.to_s
slug = origin[%r{\A(?:https?://(?:[^/]*@)?|ssh://git@|git@)github\.com[/:]([\w.-]+/[\w.-]+)/?\z}, 1]&.sub(/\.git\z/, "")
has_github = !slug.to_s.empty?

base_refs = []
if run(*git, "rev-parse", "--verify", "--quiet", "#{base_ref}^{commit}")
  base_refs << [base_ref, "origin/#{base}"]
end
local_base_ref = "refs/heads/#{base}"
if run(*git, "rev-parse", "--verify", "--quiet", "#{local_base_ref}^{commit}")
  base_refs << [local_base_ref, base]
end

worktrees = config.fetch("worktrees", {})
parent = File.expand_path(setting(worktrees["parent"], "worktrees.parent"), main) if worktrees.key?("parent")
t3_roots = ["~/.t3/worktrees"]
t3_roots << setting(worktrees["t3"], "worktrees.t3") if worktrees.key?("t3")
t3_roots = t3_roots.map { |path| canonical(File.expand_path(path, main)) }.uniq
sim = config["simulators"]
if sim
  prefix = setting(sim["prefix"], "simulators.prefix")
  abort "Config error: simulators.number must be issue" unless sim["number"] == "issue"
  protected_names = strings(sim["protected"], "simulators.protected")
end
artifacts = config["artifacts"]
if artifacts
  directory = setting(artifacts["directory"], "artifacts.directory") if artifacts.key?("directory")
  external = strings(artifacts.fetch("external", []), "artifacts.external")
end

def contained_in_base?(git, head, base_refs)
  base_refs.find { |ref, _| run(*git, "merge-base", "--is-ancestor", head, ref) }
end

def under_root?(path, roots)
  real = canonical(path)
  roots.any? { |dir| real == dir || real.start_with?(dir + "/") }
end

def contains_registered_worktree?(path, registered)
  prefix = path.end_with?("/") ? path : "#{path}/"
  registered.any? { |other| other != path && other.start_with?(prefix) }
end

eligible = manual = managed = builds = deleted = unselected = refused = 0
matched_worktrees = []
matched_simulators = []

puts "== Git worktrees (excluding the main worktree) =="
puts "Note: removing a worktree also deletes ignored files inside it (for example .env); back up anything you need first."
if mode == "delete" && worktree_targets.include?(main_canonical)
  puts "\n- #{main}", "    decision: preserve (main worktree; never removed)"
  refused += 1
  matched_worktrees << main_canonical
end

trees.drop(1).each do |tree|
  path = tree.fetch("worktree")
  path_key = canonical(path)
  selected = mode == "delete" && worktree_targets.include?(path_key)
  matched_worktrees << path_key if selected
  branch_ref = tree["branch"]
  branch = branch_ref&.start_with?("refs/heads/") ? branch_ref.delete_prefix("refs/heads/") : nil
  status = run("git", "-C", path, "status", "--porcelain", "--untracked-files=normal") if File.directory?(path)
  changes = status.nil? ? "unknown" : (status.empty? ? "none" : "present")
  prs = if branch && has_github
    read_json("gh", "pr", "list", "-R", slug, "--head", branch, "--state", "all",
              "--json", "number,state,headRefOid,isCrossRepository,baseRefName")
  end
  known = has_github && prs.is_a?(Array) && prs.all? { |pr| pr.is_a?(Hash) && %w[MERGED OPEN CLOSED].include?(pr["state"]) }
  summary = if !branch
    "not applicable (no branch)"
  elsif !has_github
    "not applicable (no GitHub origin)"
  elsif known
    prs.empty? ? "none" : prs.map { |pr| "##{pr['number']} #{pr['state']}" }.join(", ")
  else
    "unknown"
  end
  open_pr = has_github && known && prs.any? { |pr| pr["state"] == "OPEN" }
  # A merged PR proves the merge only for the same repository, target base, and current tip.
  merged = has_github && known && prs.any? do |pr|
    pr["state"] == "MERGED" && pr["isCrossRepository"] == false &&
      pr["baseRefName"] == base && pr["headRefOid"] == tree["HEAD"]
  end
  in_base = contained_in_base?(git, tree["HEAD"], base_refs)
  in_base_text = in_base ? "yes (#{in_base[1]})" : "no"
  puts "\n- #{path}",
       "    branch: #{branch || (tree.key?('detached') ? 'none (detached HEAD)' : 'none')}",
       "    uncommitted changes: #{changes}",
       "    PR: #{summary}",
       "    contained in base: #{in_base_text}"

  if under_root?(path, t3_roots)
    puts "    decision: clean up with the managing tool (not removed by this script)"
    managed += 1
    if selected
      refused += 1
      puts "    selected: refused (managed by another tool)"
    end
    next
  end
  reason = if tree.key?("bare")
    "bare worktree"
  elsif branch_ref == "refs/heads/#{base}"
    "integration target branch (#{base})"
  elsif tree.key?("locked")
    "locked (in use or marked to keep)"
  elsif !branch
    branch_ref ? "branch is not a local branch" : "no branch"
  elsif contains_registered_worktree?(path_key, registered)
    "contains another registered worktree"
  elsif !File.directory?(path)
    "path not found"
  elsif status.nil?
    "cannot read uncommitted changes"
  elsif !status.empty?
    "uncommitted changes present"
  elsif has_github && !known
    "PR status unknown"
  elsif open_pr
    "open PR exists"
  elsif !merged && !in_base
    has_github ? "PR not merged and branch not contained in base" : "branch not contained in base (no PR lookup)"
  end
  if reason
    puts "    decision: check manually (preserve; #{reason})"
    manual += 1
    if selected
      refused += 1
      puts "    selected: refused (not removed)"
    end
    next
  end

  eligible += 1
  if mode != "delete"
    puts "    decision: confirm ownership and end of use (select with --worktree #{path})"
    next
  end
  unless selected
    unselected += 1
    puts "    decision: not selected (preserve; select with --worktree #{path})"
    next
  end

  puts "    decision: selected (ownership and end of use confirmed by selection)"
  unless run("git", "-C", path, "rev-parse", "HEAD")&.chomp == tree["HEAD"] &&
         run("git", "-C", path, "symbolic-ref", "HEAD")&.chomp == tree["branch"] &&
         run(*git, "worktree", "remove", path)
    puts "    note: could not remove worktree: #{path}"
    refused += 1
    next
  end
  deleted += 1
  puts "    removed: worktree #{path}"
  tip = run(*git, "rev-parse", branch_ref)&.chomp
  if tip == tree["HEAD"]
    flag = merged ? "-D" : "-d"
    if run(*git, "branch", flag, "--", branch)
      puts "    removed: branch #{branch} (git branch #{flag})"
    elsif flag == "-d" && in_base && run(*git, "branch", "-D", "--", branch)
      puts "    removed: branch #{branch} (git branch -D)"
    else
      puts "    note: could not remove branch #{branch}"
    end
  else
    puts "    note: branch #{branch} moved; left in place"
  end
end
puts "  (no worktrees)" if trees.size == 1

worktree_targets.each do |target|
  next if matched_worktrees.include?(target)
  puts "\n- #{target}", "    decision: preserve (selected worktree not found; not removed)"
  refused += 1
end

if parent
  puts "\n== Unregistered folders in #{File.basename(parent)}/ (not removed) =="
  entries = File.directory?(parent) ? Dir.glob("*", base: parent).sort.map { |name| File.join(parent, name) } : []
  entries.select! { |path| File.directory?(path) && !registered.include?(canonical(path)) }
  entries.each do |path|
    puts "\n- #{path}", "    size: #{size(path)}", "    decision: check manually (preserve; unregistered folder)"
    manual += 1
  end
  puts "  (no unregistered folders)" if entries.empty?
end

if sim
  puts "\n== Simulators (names starting with #{prefix.rstrip}) =="
  data = read_json("xcrun", "simctl", "list", "devices", "-j")
  runtimes = data["devices"] if data.is_a?(Hash)
  if runtimes.is_a?(Hash) && runtimes.values.all? { |list| list.is_a?(Array) }
    devices = runtimes.sort.flat_map(&:last).select do |device|
      device.is_a?(Hash) && device["name"].is_a?(String) && device["name"].start_with?(prefix)
    end
    devices.each do |device|
      name, udid, state = device.values_at("name", "udid", "state")
      udid_key = udid.to_s
      selected = mode == "delete" && simulator_targets.include?(udid_key)
      matched_simulators << udid_key if selected
      number = name.delete_prefix(prefix)[/\A\d+/]
      issue = if number && has_github
        read_json("gh", "issue", "view", number, "-R", slug, "--json", "state")
      end
      issue_state = issue.is_a?(Hash) ? issue["state"] : nil
      puts "\n- #{name}", "    UDID: #{udid || 'unknown'}", "    state: #{state || 'unknown'}"
      puts(number ? "    issue ##{number}: #{issue_state || 'unknown'}" : "    issue: unknown (name does not start with a number)")
      reason = if protected_names.include?(name)
        "protected name"
      elsif !number
        "cannot read issue number from name"
      elsif !issue_state
        "issue state unknown"
      elsif issue_state != "CLOSED"
        "issue is not CLOSED (#{issue_state})"
      elsif state == "Booted"
        "in use (Booted)"
      elsif state != "Shutdown" || !udid.to_s.match?(/\A\h{8}-(?:\h{4}-){3}\h{12}\z/)
        "state or UDID cannot be confirmed as stopped"
      end
      if reason
        puts "    decision: check manually (preserve; #{reason})"
        manual += 1
        if selected
          refused += 1
          puts "    selected: refused (not removed)"
        end
        next
      end
      eligible += 1
      if mode != "delete"
        puts "    decision: confirm ownership and end of use (select with --simulator #{udid})"
        next
      end
      unless selected
        unselected += 1
        puts "    decision: not selected (preserve; select with --simulator #{udid})"
        next
      end
      puts "    decision: selected (ownership and end of use confirmed by selection)"
      if run("xcrun", "simctl", "delete", udid)
        puts "    removed: simulator #{name}"
        deleted += 1
      else
        puts "    note: could not remove simulator #{name}"
        refused += 1
      end
    end
    puts "  (no simulators starting with #{prefix.rstrip})" if devices.empty?
  else
    puts "  could not read the simulator list"
  end
end

simulator_targets.each do |udid|
  next if matched_simulators.include?(udid)
  puts "\n- #{udid}", "    decision: preserve (selected simulator not found; not removed)"
  refused += 1
end

if artifacts
  puts "\n== Build leftovers (listed only; not removed) =="
  folders = directory ? paths.map { |path| File.expand_path(directory, path) } : []
  folders.concat(external.flat_map { |pattern| Dir.glob(File.expand_path(pattern, main)).sort })
  folders.uniq.each do |path|
    next unless File.directory?(path)
    puts "\n- #{path}", "    size: #{size(path)}"
    builds += 1
  end
  puts "  (no build leftovers)" if builds.zero?
end

puts "\n== Summary ==", "Eligible when explicitly selected: #{eligible}", "Check manually: #{manual}",
     "Managed by another tool: #{managed}", "Build leftovers: #{builds} (listed only; not removed)"
if mode == "delete"
  puts "Removed: #{deleted}", "Not selected (preserved): #{unselected}", "Selected but preserved: #{refused}"
else
  puts "List only. To remove a confirmed item, pass --delete with --worktree <absolute path> or --simulator <UDID>."
end
exit 1 if refused > 0
RUBY
