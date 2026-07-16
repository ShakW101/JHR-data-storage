class ExtractionPromptError(Exception):
    def __init__(self, error_code: str, message: str):
        self.error_code = error_code
        super().__init__(message)


class ExtractionPromptMetadataIncomplete(ExtractionPromptError):
    def __init__(self, status: dict):
        self.status = status
        super().__init__(
            "AI_PROMPT_METADATA_INCOMPLETE",
            "The AI extraction prompt cannot be generated until all active metadata descriptions are complete.",
        )
