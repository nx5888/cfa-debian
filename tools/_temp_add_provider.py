import json

with open(r'C:\Users\Administrator\.qwenpaw\workspaces\default\agent.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

# Add OpenCode Go provider to llm_routing
# The llm_routing has local and cloud - let's add OpenCode Go as a cloud provider with multiple models
if 'llm_routing' not in data:
    data['llm_routing'] = {}

# Add providers list to llm_routing for model selection in UI
data['llm_routing']['providers'] = [
    {
        "id": "opencode_go",
        "name": "OpenCode Go",
        "type": "cloud",
        "api_base": "https://api.deepseek.com/v1",
        "api_key_env": "DEEPSEEK_API_KEY",
        "models": [
            {
                "id": "deepseek-v4-flash",
                "name": "DeepSeek V4 Flash",
                "context_length": 32768,
                "capabilities": ["chat", "completion"]
            },
            {
                "id": "deepseek-v4-pro",
                "name": "DeepSeek V4 Pro",
                "context_length": 131072,
                "capabilities": ["chat", "completion", "reasoning"],
                "default_parameters": {
                    "temperature": 0.7,
                    "max_tokens": 4096
                }
            }
        ]
    }
]

# Also add cloud provider configuration (referenced by the providers list)
data['llm_routing']['cloud'] = {
    "provider_id": "opencode_go",
    "model": "deepseek-v4-pro",
    "api_key": "sk-3ZcRRb6mRXBP0bgTQ1hdzIafQemmU5529b34PlNMNKdw6j2qjeSHx6MlfSsLlpOm"
}

# Keep local provider for local models
if 'local' not in data['llm_routing']:
    data['llm_routing']['local'] = {
        "provider_id": "",
        "model": ""
    }

# Update active_model to use the new provider (optional - user can switch in UI)
# data['active_model'] = {
#     "provider_id": "opencode_go",
#     "model": "deepseek-v4-pro"
# }

with open(r'C:\Users\Administrator\.qwenpaw\workspaces\default\agent.json', 'w', encoding='utf-8') as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print("Successfully added OpenCode Go provider with DeepSeek V4 Flash and V4 Pro models")
