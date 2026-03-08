package com.example.payments;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.math.BigDecimal;

@RestController
@RequestMapping("/api/v1")
public class PaymentController {

    @Autowired
    private PaymentService paymentService;

    @PostMapping("/payments")
    public ResponseEntity<?> processPayment(@RequestBody PaymentRequest request) {
        if (request == null || request.getOrderId() == null) {
            return ResponseEntity.badRequest().body("Payment request and order ID are required");
        }

        if (request.getAmount() == null || request.getAmount().compareTo(BigDecimal.ZERO) <= 0) {
            return ResponseEntity.badRequest().body("Payment amount must be positive");
        }

        String paymentMethod = request.getPaymentMethod();
        PaymentResult result;

        switch (paymentMethod) {
            case "CREDIT_CARD":
                if (request.getCardNumber() == null || request.getCardNumber().length() != 16) {
                    return ResponseEntity.badRequest().body("Invalid credit card number");
                }
                result = paymentService.chargeCreditCard(request);
                break;
            case "DEBIT_CARD":
                if (request.getCardNumber() == null || request.getCardNumber().length() != 16) {
                    return ResponseEntity.badRequest().body("Invalid debit card number");
                }
                result = paymentService.chargeDebitCard(request);
                break;
            case "BANK_TRANSFER":
                if (request.getBankAccountNumber() == null) {
                    return ResponseEntity.badRequest().body("Bank account number is required");
                }
                result = paymentService.initiateBankTransfer(request);
                break;
            default:
                return ResponseEntity.badRequest().body("Unsupported payment method: " + paymentMethod);
        }

        if (result.isSuccess()) {
            return ResponseEntity.status(HttpStatus.CREATED).body(result);
        } else {
            return ResponseEntity.status(HttpStatus.PAYMENT_REQUIRED).body(result);
        }
    }
}
