package com.example.orders;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.Optional;
import java.util.UUID;

@Service
public class OrderService {

    @Autowired
    private OrderRepository orderRepository;

    @Autowired
    private PaymentGateway paymentGateway;

    public OrderResult processOrder(Order order) {
        if (order == null) {
            throw new IllegalArgumentException("Order must not be null");
        }

        BigDecimal total = BigDecimal.ZERO;
        for (OrderItem item : order.getItems()) {
            if (item.getQuantity() <= 0) {
                throw new IllegalArgumentException("Item quantity must be positive: " + item.getProductId());
            }
            total = total.add(item.getPrice().multiply(BigDecimal.valueOf(item.getQuantity())));
        }

        order.setTotalAmount(total);
        order.setOrderId(UUID.randomUUID().toString());
        order.setCreatedAt(Instant.now());

        switch (order.getPriority()) {
            case HIGH:
                order.setEstimatedDeliveryDays(1);
                break;
            case MEDIUM:
                order.setEstimatedDeliveryDays(3);
                break;
            case LOW:
                order.setEstimatedDeliveryDays(7);
                break;
            default:
                order.setEstimatedDeliveryDays(5);
                break;
        }

        Order saved = orderRepository.save(order);
        return new OrderResult(saved.getOrderId(), "CREATED", total);
    }

    public boolean validateOrder(Order order) {
        if (order == null) {
            return false;
        }

        if (order.getCustomerId() == null || order.getCustomerId().isBlank()) {
            return false;
        }

        if (order.getItems() == null || order.getItems().isEmpty()) {
            return false;
        }

        for (OrderItem item : order.getItems()) {
            if (item.getPrice() == null || item.getPrice().compareTo(BigDecimal.ZERO) <= 0) {
                return false;
            }
            if (item.getProductId() == null || item.getProductId().isBlank()) {
                return false;
            }
        }

        if (order.getShippingAddress() != null && order.getShippingAddress().getZip() != null) {
            String zip = order.getShippingAddress().getZip();
            if (!zip.matches("\\d{5}(-\\d{4})?")) {
                return false;
            }
        }

        return true;
    }

    public Optional<Order> findById(String orderId) {
        return orderRepository.findById(orderId);
    }
}
