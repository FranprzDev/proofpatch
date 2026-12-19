// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// @notice Generated from artifacts/model.json. Do not edit by hand.
library PatchFixtures {
    int256 internal constant PROBE0_SCORE = 16674653;
    uint64 internal constant PROBE0_BM = 240741270020;
    function probe0X() internal pure returns (uint8[] memory x) {
        x = new uint8[](40);

        x[0] = 0;
        x[1] = 0;
        x[2] = 1;
        x[3] = 0;
        x[4] = 0;
        x[5] = 0;
        x[6] = 0;
        x[7] = 0;
        x[8] = 0;
        x[9] = 1;
        x[10] = 0;
        x[11] = 0;
        x[12] = 0;
        x[13] = 0;
        x[14] = 1;
        x[15] = 0;
        x[16] = 0;
        x[17] = 0;
        x[18] = 1;
        x[19] = 1;
        x[20] = 0;
        x[21] = 0;
        x[22] = 1;
        x[23] = 0;
        x[24] = 1;
        x[25] = 0;
        x[26] = 1;
        x[27] = 1;
        x[28] = 0;
        x[29] = 0;
        x[30] = 0;
        x[31] = 0;
        x[32] = 0;
        x[33] = 0;
        x[34] = 0;
        x[35] = 1;
        x[36] = 1;
        x[37] = 1;
        x[38] = 0;
        x[39] = 0;
    }

    function patchA() internal pure returns (uint16[] memory idx, int16[] memory val) {
        idx = new uint16[](10);
        val = new int16[](10);
        idx[0] = 0; val[0] = -7243;
        idx[1] = 64; val[1] = -4907;
        idx[2] = 160; val[2] = -1431;
        idx[3] = 208; val[3] = -370;
        idx[4] = 241; val[4] = -3043;
        idx[5] = 277; val[5] = 3038;
        idx[6] = 337; val[6] = 1982;
        idx[7] = 353; val[7] = -3501;
        idx[8] = 513; val[8] = 5518;
        idx[9] = 624; val[9] = -2766;
    }

    function patchB() internal pure returns (uint16[] memory idx, int16[] memory val) {
        idx = new uint16[](7);
        val = new int16[](7);
        idx[0] = 0; val[0] = -1099;
        idx[1] = 145; val[1] = -5192;
        idx[2] = 272; val[2] = -34;
        idx[3] = 288; val[3] = -1147;
        idx[4] = 592; val[4] = 1253;
        idx[5] = 608; val[5] = -2539;
        idx[6] = 624; val[6] = -2766;
    }

    function patchC() internal pure returns (uint16[] memory idx, int16[] memory val) {
        idx = new uint16[](4);
        val = new int16[](4);
        idx[0] = 1; val[0] = -7243;
        idx[1] = 32; val[1] = 803;
        idx[2] = 65; val[2] = 213;
        idx[3] = 560; val[3] = -4819;
    }

}