from pathlib import Path
from wspy.utils.log import _internal_log
from abc import ABC, abstractmethod
from enum import StrEnum


import os
import subprocess


class EncryptActionType(StrEnum):
    ENCRYPT = "encrypt"
    DECRYPT = "decrypt"


class BaseEncryptUtility(ABC):
    @abstractmethod
    def encrypt(self, data: bytes) -> bytes:
        pass

    @abstractmethod
    def decrypt(self, data: bytes) -> bytes:
        pass


class DPAPIEncrypt(BaseEncryptUtility):
    """DPAPI-based encryption utility for Windows systems only."""

    def __init__(
        self,
        red_install_dir: str | Path = r"C:\Program Files\Wherescape\RED",
    ) -> None:
        if os.name != "nt":
            msg = "DPAPI is only supported on Windows"
            raise NotImplementedError(msg)
        self.red_install_dir = red_install_dir
        self.jre = Path(red_install_dir) / "jre" / "bin" / "java.exe"
        self.jar = Path(red_install_dir) / "Standalone" / "encryption-util.jar"

        if not self.jre.exists():
            msg = f"Java Runtime Environment not found at {self.jre}"
            _internal_log("ERROR", msg)
            raise FileNotFoundError(msg)
        if not self.jar.exists():
            msg = f"RED encryption utility not found at {self.jar}"
            _internal_log("ERROR", msg)
            raise FileNotFoundError(msg)

    def _run_encryption_tool(
        self,
        action: EncryptActionType,
        data: str,
    ) -> subprocess.CompletedProcess[str] | None:
        encryption_type = "--encryption-type=DPAPI"
        if action == EncryptActionType.DECRYPT:
            encryption_type = "--decryption-type=DPAPI"

        string_to_be_encrypted = "--string-to-be-encrypted=" + data
        if action == EncryptActionType.DECRYPT:
            string_to_be_encrypted = "--string-to-be-decrypted=" + data

        cmd = [
            self.jre,
            "-jar",
            self.jar,
            action.value,
            encryption_type,
            string_to_be_encrypted,
        ]
        try:
            return subprocess.run(cmd, capture_output=True, text=True, check=True)
        except subprocess.CalledProcessError as e:
            msg = f"Failed to run Java command: {e.stderr}"
            _internal_log("ERROR", msg)
            raise e

    def encrypt(self, data: bytes, encoding: str = "utf-8") -> bytes:
        result = self._run_encryption_tool(
            EncryptActionType.ENCRYPT,
            data.decode(encoding).strip(),
        )
        return result.stdout.encode(encoding).strip()

    def decrypt(self, data: bytes, encoding: str = "utf-8") -> bytes:
        result = self._run_encryption_tool(
            EncryptActionType.DECRYPT,
            data.decode(encoding).strip(),
        )
        return result.stdout.encode(encoding).strip()
