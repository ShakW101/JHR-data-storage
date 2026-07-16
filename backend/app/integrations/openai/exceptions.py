class OpenAIConfigurationError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


class OpenAITestError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)
