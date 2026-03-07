class Plugin:
    name = "example"
    version = "1.0.0"
    description = "Example plugin that strips a !plugin prefix from chat prompts."

    def before_chat(self, payload):
        message = payload.get("message", "")
        if isinstance(message, str) and message.startswith("!plugin "):
            payload = dict(payload)
            payload["message"] = message[len("!plugin "):]
        return payload

