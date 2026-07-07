package main

import (
	"log"
	"os"

	"github.com/hyperledger/fabric-chaincode-go/shim"
	"github.com/hyperledger/fabric-contract-api-go/contractapi"
)

// main is the ChainCode entry point (Section 5.3.1). It instantiates the
// SmartContract and starts it.
//
// Two launch modes are supported from the same binary:
//
//   - Embedded mode (the default described in the thesis): the peer builds and
//     runs the ChainCode in a container it manages, and the binary registers
//     with the peer through chaincode.Start().
//   - Chaincode-as-a-Service mode: when the peer passes CHAINCODE_SERVER_ADDRESS
//     and CHAINCODE_ID, the binary instead runs as a long-lived gRPC server that
//     the peer connects to. This is used when the deployment environment cannot
//     build the ChainCode container image itself.
//
// The SmartContract logic, metrics computation and endorsement behaviour are
// identical in both modes.
func main() {
	chaincode, err := contractapi.NewChaincode(&SmartContract{})
	if err != nil {
		log.Panicf("error creating reputation chaincode: %v", err)
	}

	if address := os.Getenv("CHAINCODE_SERVER_ADDRESS"); address != "" {
		server := &shim.ChaincodeServer{
			CCID:     os.Getenv("CHAINCODE_ID"),
			Address:  address,
			CC:       chaincode,
			TLSProps: shim.TLSProperties{Disabled: true},
		}
		if err := server.Start(); err != nil {
			log.Panicf("error starting reputation chaincode server: %v", err)
		}
		return
	}

	if err := chaincode.Start(); err != nil {
		log.Panicf("error starting reputation chaincode: %v", err)
	}
}
