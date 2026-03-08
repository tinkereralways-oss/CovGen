package com.example.orders;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.Optional;

@RestController
@RequestMapping("/api/v1")
public class OrderController {

    @Autowired
    private OrderService orderService;

    @PostMapping("/orders")
    public ResponseEntity<?> createOrder(@RequestBody Order order) {
        if (order == null || order.getItems() == null) {
            return ResponseEntity.badRequest().body("Order and items must not be null");
        }

        if (order.getItems().isEmpty()) {
            return ResponseEntity.badRequest().body("Order must contain at least one item");
        }

        boolean valid = orderService.validateOrder(order);
        if (!valid) {
            return ResponseEntity.status(HttpStatus.UNPROCESSABLE_ENTITY)
                    .body("Order validation failed");
        }

        OrderResult result = orderService.processOrder(order);
        return ResponseEntity.status(HttpStatus.CREATED).body(result);
    }

    @GetMapping("/orders/{id}")
    public ResponseEntity<?> getOrder(@PathVariable("id") String orderId) {
        if (orderId == null || orderId.isBlank()) {
            return ResponseEntity.badRequest().body("Order ID must not be blank");
        }

        Optional<Order> order = orderService.findById(orderId);

        if (order.isPresent()) {
            return ResponseEntity.ok(order.get());
        } else {
            return ResponseEntity.status(HttpStatus.NOT_FOUND)
                    .body("Order not found: " + orderId);
        }
    }
}
