class PolicyMeshError(Exception):
    """Base exception for expected application errors."""
class UnsupportedFileError(PolicyMeshError): pass
class ExtractionError(PolicyMeshError): pass
class EmptyDocumentError(PolicyMeshError): pass
class AuthorizationError(PolicyMeshError): pass
